import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from scripts.verify_week02_ingestion import collect_ingestion_stats, evaluate_ingestion_gate, main


class _FakeSession:
    """Lightweight session double returning predefined Paper-like objects from scalars()."""

    def __init__(self, papers):
        self._papers = papers

    def scalars(self, stmt):
        return iter(self._papers)


def test_evaluate_ingestion_gate_passes_when_thresholds_met():
    stats = {
        "total_papers": 52,
        "parsed_papers": 51,
        "failed_papers": 1,
        "papers_with_sections": 51,
        "parse_failure_rate_pct": 1.92,
    }
    passed, reasons = evaluate_ingestion_gate(stats, min_papers=50, max_failure_rate_pct=5.0)
    assert passed is True
    assert reasons == []


def test_evaluate_ingestion_gate_flags_low_count_or_high_failure_rate():
    stats_low = {
        "total_papers": 48,
        "parsed_papers": 48,
        "failed_papers": 0,
        "papers_with_sections": 45,
        "parse_failure_rate_pct": 0.0,
    }
    passed_low, reasons_low = evaluate_ingestion_gate(stats_low, min_papers=50, max_failure_rate_pct=5.0)
    assert passed_low is False
    assert any("papers_with_sections" in r for r in reasons_low)

    stats_fail = {
        "total_papers": 60,
        "parsed_papers": 55,
        "failed_papers": 5,
        "papers_with_sections": 55,
        "parse_failure_rate_pct": 8.33,
    }
    passed_fail, reasons_fail = evaluate_ingestion_gate(stats_fail, min_papers=50, max_failure_rate_pct=5.0)
    assert passed_fail is False
    assert any("parse_failure_rate_pct" in r for r in reasons_fail)


def test_evaluate_ingestion_gate_exact_boundary_passes():
    stats = {
        "total_papers": 50,
        "parsed_papers": 50,
        "failed_papers": 0,
        "papers_with_sections": 50,
        "parse_failure_rate_pct": 5.0,
    }
    passed, reasons = evaluate_ingestion_gate(stats, min_papers=50, max_failure_rate_pct=5.0)
    assert passed is True
    assert reasons == []


def test_collect_ingestion_stats_counts_parsed_sections_and_failures():
    papers = [
        SimpleNamespace(
            arxiv_id="2612.00001v1",
            pdf_processed=True,
            sections=[{"title": "Intro", "content": "a"}, {"title": "Method", "content": "b"}],
            raw_text="x" * 100,
        ),
        SimpleNamespace(
            arxiv_id="2612.00002v1",
            pdf_processed=True,
            sections=[{"title": "Abstract", "content": "c"}],
            raw_text="y" * 200,
        ),
        # Processed=True but empty/None sections should NOT count toward papers_with_sections
        SimpleNamespace(
            arxiv_id="2612.00003v1",
            pdf_processed=True,
            sections=[],
            raw_text="z" * 30,
        ),
        SimpleNamespace(
            arxiv_id="2612.00004v1",
            pdf_processed=False,
            sections=[{"title": "Ignored", "content": "should not count"}],
            raw_text=None,
        ),
    ]
    stats = collect_ingestion_stats(_FakeSession(papers))

    assert stats["total_papers"] == 4
    assert stats["parsed_papers"] == 3
    assert stats["failed_papers"] == 1
    assert stats["papers_with_sections"] == 2
    assert stats["parse_failure_rate_pct"] == 25.0
    assert stats["avg_sections_per_paper"] == 1.0
    assert stats["avg_raw_text_chars"] == 110.0
    assert stats["failed_arxiv_ids"] == ["2612.00004v1"]


def test_collect_ingestion_stats_handles_empty_database():
    stats = collect_ingestion_stats(_FakeSession([]))

    assert stats == {
        "total_papers": 0,
        "parsed_papers": 0,
        "failed_papers": 0,
        "papers_with_sections": 0,
        "parse_failure_rate_pct": 100.0,
        "avg_sections_per_paper": 0.0,
        "avg_raw_text_chars": 0.0,
        "failed_arxiv_ids": [],
    }


def test_main_exit_codes_and_json_output(capsys):
    papers = [
        SimpleNamespace(
            arxiv_id="2612.00001v1",
            pdf_processed=True,
            sections=[{"title": "Intro", "content": "hello"}],
            raw_text="hello world",
        )
    ]
    session_cm = MagicMock()
    session_cm.__enter__.return_value = _FakeSession(papers)
    session_cm.__exit__.return_value = False
    fake_db = SimpleNamespace(get_session=MagicMock(return_value=session_cm), teardown=MagicMock())

    with patch("scripts.verify_week02_ingestion.make_database", return_value=fake_db):
        exit_pass = main(["--min-papers", "1", "--max-failure-rate", "5.0", "--json"])
        captured = capsys.readouterr()
        payload = json.loads(captured.out)
        assert exit_pass == 0
        assert payload["passed"] is True
        assert payload["reasons"] == []
        assert payload["stats"]["papers_with_sections"] == 1

        exit_fail = main(["--min-papers", "10", "--max-failure-rate", "5.0"])
        assert exit_fail == 1

    assert fake_db.teardown.call_count == 2


def test_script_can_be_executed_directly_as_cli():
    repo_root = Path(__file__).resolve().parents[2]
    script_path = repo_root / "scripts" / "verify_week02_ingestion.py"
    result = subprocess.run(
        [sys.executable, str(script_path), "--help"],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert "--min-papers" in result.stdout
    assert "--max-failure-rate" in result.stdout

