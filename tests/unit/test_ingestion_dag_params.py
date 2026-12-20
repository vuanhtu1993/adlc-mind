import sys
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

DAGS_DIR = str(Path(__file__).resolve().parents[2] / "airflow" / "dags")
if DAGS_DIR not in sys.path:
    sys.path.insert(0, DAGS_DIR)

from arxiv_ingestion import fetching, indexing


def test_fetch_daily_papers_uses_dag_run_conf_date_range_and_max_results():
    mock_run = AsyncMock(
        return_value={"papers_fetched": 10, "pdfs_downloaded": 10, "pdfs_parsed": 10, "papers_stored": 10, "errors": []}
    )
    ti = MagicMock()
    dag_run = SimpleNamespace(
        conf={"max_results": 10, "from_date": "20261201", "to_date": "20261220", "process_pdfs": True}
    )

    with patch.object(fetching, "run_paper_ingestion_pipeline", mock_run):
        result = fetching.fetch_daily_papers(dag_run=dag_run, ti=ti)

    mock_run.assert_awaited_once_with(
        target_date="20261220",
        from_date="20261201",
        to_date="20261220",
        max_results=10,
        process_pdfs=True,
    )
    assert result["papers_stored"] == 10
    assert result["date"] == "20261220"
    ti.xcom_push.assert_called_once()


def test_fetch_daily_papers_defaults_to_yesterday_when_no_conf():
    mock_run = AsyncMock(
        return_value={"papers_fetched": 2, "pdfs_downloaded": 2, "pdfs_parsed": 2, "papers_stored": 2, "errors": []}
    )
    ti = MagicMock()
    execution_date = datetime(2026, 12, 20, 6, 0, 0)

    with patch.object(fetching, "run_paper_ingestion_pipeline", mock_run):
        result = fetching.fetch_daily_papers(execution_date=execution_date, dag_run=SimpleNamespace(conf={}), ti=ti)

    mock_run.assert_awaited_once_with(
        target_date="20261219",
        from_date=None,
        to_date=None,
        max_results=None,
        process_pdfs=True,
    )
    assert result["date"] == "20261219"
    ti.xcom_push.assert_called_once_with(key="fetch_results", value=result)


def test_run_paper_ingestion_pipeline_applies_overrides_and_defaults():
    import asyncio

    arxiv_client = SimpleNamespace(max_results=15)
    session_cm = MagicMock()
    session_cm.__enter__.return_value = "db_session"
    session_cm.__exit__.return_value = False
    database = SimpleNamespace(get_session=MagicMock(return_value=session_cm))
    metadata_fetcher = SimpleNamespace(fetch_and_process_papers=AsyncMock(return_value={"papers_fetched": 3}))

    with patch.object(
        fetching,
        "get_cached_services",
        return_value=(arxiv_client, None, database, metadata_fetcher, None),
    ):
        asyncio.run(
            fetching.run_paper_ingestion_pipeline(
                target_date="20261220",
                process_pdfs=False,
                max_results=5,
                from_date="20261201",
                to_date="20261220",
            )
        )
        asyncio.run(fetching.run_paper_ingestion_pipeline(target_date="20261219"))

    assert metadata_fetcher.fetch_and_process_papers.await_count == 2
    metadata_fetcher.fetch_and_process_papers.assert_any_await(
        max_results=5,
        from_date="20261201",
        to_date="20261220",
        process_pdfs=False,
        store_to_db=True,
        db_session="db_session",
    )
    metadata_fetcher.fetch_and_process_papers.assert_any_await(
        max_results=15,
        from_date="20261219",
        to_date="20261219",
        process_pdfs=True,
        store_to_db=True,
        db_session="db_session",
    )


def test_index_papers_hybrid_skips_when_flag_or_missing_jina_key():
    ti = MagicMock()
    dag_run_skip = SimpleNamespace(conf={"skip_indexing": True})

    result_flag = indexing.index_papers_hybrid(dag_run=dag_run_skip, ti=ti)
    assert result_flag["skipped"] is True
    assert result_flag["papers_processed"] == 0
    assert result_flag["total_chunks_created"] == 0
    assert result_flag["total_chunks_indexed"] == 0
    assert result_flag["total_embeddings_generated"] == 0
    ti.xcom_push.assert_called_with(key="hybrid_index_stats", value=result_flag)

    ti.reset_mock()
    fake_settings = SimpleNamespace(jina_api_key="   ")
    with patch.object(indexing, "get_settings", return_value=fake_settings):
        result_no_key = indexing.index_papers_hybrid(dag_run=SimpleNamespace(conf={}), ti=ti)
    assert result_no_key["skipped"] is True
    assert "JINA_API_KEY" in result_no_key["reason"]
    assert result_no_key["papers_processed"] == 0
    ti.xcom_push.assert_called_with(key="hybrid_index_stats", value=result_no_key)


def test_run_paper_ingestion_pipeline_preserves_single_sided_date_range():
    mock_arxiv = SimpleNamespace(max_results=15)
    mock_session = MagicMock()
    mock_db = MagicMock()
    mock_db.get_session.return_value.__enter__.return_value = mock_session
    mock_fetcher = MagicMock()
    mock_fetcher.fetch_and_process_papers = AsyncMock(return_value={"papers_fetched": 5})

    with patch.object(
        fetching,
        "get_cached_services",
        return_value=(mock_arxiv, None, mock_db, mock_fetcher, None),
    ):
        import asyncio

        asyncio.run(
            fetching.run_paper_ingestion_pipeline(
                target_date="20261201",
                from_date="20261201",
                to_date=None,
                max_results="10",
            )
        )

    mock_fetcher.fetch_and_process_papers.assert_awaited_once_with(
        max_results=10,
        from_date="20261201",
        to_date=None,
        process_pdfs=True,
        store_to_db=True,
        db_session=mock_session,
    )
