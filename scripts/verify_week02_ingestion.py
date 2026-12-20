"""Week 02 ingestion verification CLI and quality-gate helpers."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Sequence

# Ensure project root is importable when executed directly as `python scripts/verify_week02_ingestion.py`.
_PROJECT_ROOT = str(Path(__file__).resolve().parents[1])
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.db.factory import make_database
from src.models.paper import Paper


def collect_ingestion_stats(session: Session) -> dict[str, Any]:
    """Collect PDF ingestion and section-extraction metrics from the papers table."""
    papers = list(session.scalars(select(Paper)))
    total_papers = len(papers)

    parsed_papers_list = [paper for paper in papers if paper.pdf_processed is True]
    parsed_papers = len(parsed_papers_list)
    failed_arxiv_ids = [paper.arxiv_id for paper in papers if paper.pdf_processed is not True]
    failed_papers = len(failed_arxiv_ids)

    papers_with_sections = sum(
        1 for paper in parsed_papers_list if isinstance(paper.sections, list) and len(paper.sections) > 0
    )

    # Empty database must fail the ingestion gate rather than report 0% failure.
    parse_failure_rate_pct = round((failed_papers / total_papers) * 100, 2) if total_papers > 0 else 100.0

    total_sections = sum(len(paper.sections) for paper in parsed_papers_list if isinstance(paper.sections, list))
    total_raw_chars = sum(len(paper.raw_text) for paper in parsed_papers_list if isinstance(paper.raw_text, str))

    avg_sections_per_paper = round(total_sections / parsed_papers, 2) if parsed_papers > 0 else 0.0
    avg_raw_text_chars = round(total_raw_chars / parsed_papers, 2) if parsed_papers > 0 else 0.0

    return {
        "total_papers": total_papers,
        "parsed_papers": parsed_papers,
        "failed_papers": failed_papers,
        "papers_with_sections": papers_with_sections,
        "parse_failure_rate_pct": parse_failure_rate_pct,
        "avg_sections_per_paper": avg_sections_per_paper,
        "avg_raw_text_chars": avg_raw_text_chars,
        "failed_arxiv_ids": failed_arxiv_ids,
    }


def evaluate_ingestion_gate(
    stats: dict[str, Any],
    min_papers: int = 50,
    max_failure_rate_pct: float = 5.0,
) -> tuple[bool, list[str]]:
    """Evaluate collected ingestion metrics against minimum count and failure-rate thresholds."""
    reasons: list[str] = []

    papers_with_sections = int(stats.get("papers_with_sections", 0))
    parse_failure_rate_pct = float(stats.get("parse_failure_rate_pct", 100.0))

    if papers_with_sections < min_papers:
        reasons.append(f"papers_with_sections ({papers_with_sections}) is below min_papers ({min_papers})")

    if parse_failure_rate_pct > max_failure_rate_pct:
        reasons.append(
            f"parse_failure_rate_pct ({parse_failure_rate_pct:.2f}%) exceeds max_failure_rate_pct ({max_failure_rate_pct:.2f}%)"
        )

    return len(reasons) == 0, reasons


def format_summary_table(
    stats: dict[str, Any],
    passed: bool,
    reasons: list[str],
    min_papers: int,
    max_failure_rate_pct: float,
) -> str:
    """Format ingestion verification stats into a human-readable summary table."""
    rows = [
        ("total_papers", str(stats["total_papers"])),
        ("parsed_papers", str(stats["parsed_papers"])),
        ("failed_papers", str(stats["failed_papers"])),
        ("papers_with_sections", f"{stats['papers_with_sections']} (min: {min_papers})"),
        ("parse_failure_rate_pct", f"{stats['parse_failure_rate_pct']:.2f}% (max: {max_failure_rate_pct:.2f}%)"),
        ("avg_sections_per_paper", f"{stats['avg_sections_per_paper']:.2f}"),
        ("avg_raw_text_chars", f"{stats['avg_raw_text_chars']:.2f}"),
        ("gate_status", "PASS" if passed else "FAIL"),
    ]
    key_width = max(len(k) for k, _ in rows)
    val_width = max(len(v) for _, v in rows)
    border = f"+-{'-' * key_width}-+-{'-' * val_width}-+"

    lines = [
        "Week 02 Ingestion Verification Summary",
        border,
        *(f"| {k.ljust(key_width)} | {v.ljust(val_width)} |" for k, v in rows),
        border,
    ]
    if stats.get("failed_arxiv_ids"):
        lines.append(f"Failed arXiv IDs: {', '.join(stats['failed_arxiv_ids'])}")
    if reasons:
        lines.append("Failure reasons:")
        lines.extend(f"  - {reason}" for reason in reasons)
    return "\n".join(lines)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Verify Week 02 arXiv PDF ingestion metrics against gate thresholds.")
    parser.add_argument("--min-papers", type=int, default=50, help="Minimum papers with non-empty sections (default: 50).")
    parser.add_argument(
        "--max-failure-rate",
        type=float,
        default=5.0,
        help="Maximum allowed parse failure rate percentage (default: 5.0).",
    )
    parser.add_argument("--json", action="store_true", help="Output verification result as JSON.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint for Week 02 ingestion verification."""
    args = _build_parser().parse_args(argv)
    database = make_database()
    try:
        with database.get_session() as session:
            stats = collect_ingestion_stats(session)
    finally:
        database.teardown()

    passed, reasons = evaluate_ingestion_gate(
        stats,
        min_papers=args.min_papers,
        max_failure_rate_pct=args.max_failure_rate,
    )

    if args.json:
        print(json.dumps({"passed": passed, "reasons": reasons, "stats": stats}, indent=2))
    else:
        print(format_summary_table(stats, passed, reasons, args.min_papers, args.max_failure_rate))

    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())

