import asyncio
import logging
from datetime import datetime, timedelta
from typing import Optional

from .common import get_cached_services

logger = logging.getLogger(__name__)


async def run_paper_ingestion_pipeline(
    target_date: Optional[str] = None,
    process_pdfs: bool = True,
    max_results: Optional[int] = None,
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
) -> dict:
    """Async wrapper for the paper ingestion pipeline.

    :param target_date: Date to fetch papers for (YYYYMMDD format)
    :param process_pdfs: Whether to download and process PDFs
    :param max_results: Optional override for maximum papers to fetch
    :param from_date: Optional start date override (YYYYMMDD format)
    :param to_date: Optional end date override (YYYYMMDD format)
    :returns: Dictionary with ingestion statistics
    """
    arxiv_client, _, database, metadata_fetcher, _ = get_cached_services()

    effective_max = int(max_results) if max_results is not None else arxiv_client.max_results
    if from_date is None and to_date is None:
        effective_from = target_date
        effective_to = target_date
    else:
        effective_from = from_date
        effective_to = to_date
    logger.info(
        f"Running ingestion pipeline (max_results={effective_max}, "
        f"from_date={effective_from}, to_date={effective_to}, process_pdfs={process_pdfs})"
    )

    with database.get_session() as session:
        return await metadata_fetcher.fetch_and_process_papers(
            max_results=effective_max,
            from_date=effective_from,
            to_date=effective_to,
            process_pdfs=process_pdfs,
            store_to_db=True,
            db_session=session,
        )


def fetch_daily_papers(**context):
    """Fetch daily papers from arXiv and store in PostgreSQL.

    This task:
    1. Determines the target date or date range (supports dag_run.conf overrides, defaults to yesterday)
    2. Fetches papers from arXiv API
    3. Downloads and processes PDFs using Docling
    4. Stores metadata and parsed content in PostgreSQL

    Note: OpenSearch indexing is handled by a separate dedicated task
    """
    logger.info("Starting daily paper fetching task")

    conf = getattr(context.get("dag_run"), "conf", None) or {}
    from_date = conf.get("from_date")
    to_date = conf.get("to_date")
    max_results = conf.get("max_results")
    process_pdfs = True if conf.get("process_pdfs") is None else conf.get("process_pdfs")

    if to_date or from_date:
        target_date = to_date or from_date
    else:
        execution_date = context.get("execution_date")
        if execution_date:
            target_dt = execution_date - timedelta(days=1)
            target_date = target_dt.strftime("%Y%m%d")
        else:
            yesterday = datetime.now() - timedelta(days=1)
            target_date = yesterday.strftime("%Y%m%d")

    logger.info(
        f"Fetching papers (target_date={target_date}, from_date={from_date}, "
        f"to_date={to_date}, max_results={max_results}, process_pdfs={process_pdfs})"
    )

    results = asyncio.run(
        run_paper_ingestion_pipeline(
            target_date=target_date,
            from_date=from_date,
            to_date=to_date,
            max_results=max_results,
            process_pdfs=process_pdfs,
        )
    )

    logger.info(f"Daily fetch complete: {results['papers_fetched']} papers for {target_date}")

    results["date"] = target_date
    ti = context.get("ti")
    if ti:
        ti.xcom_push(key="fetch_results", value=results)

    return results
