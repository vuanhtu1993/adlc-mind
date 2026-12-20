# Week 02: Data Ingestion Pipeline (arXiv + Docling + Airflow) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development, batched-subagent-dev, or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Adapt pipeline nạp dữ liệu sẵn có của `jamwithai/production-agentic-rag-course` (`ArxivClient` + `DoclingParser` + Airflow DAG `arxiv_paper_ingestion`) để chạy trên hạ tầng external PostgreSQL từ Tuần 1, đo tốc độ CPU thực tế của Docling qua lượt pilot 10 bài báo, nạp thành công **≥50 bài báo `cs.AI`** đầy đủ metadata + section text với tỷ lệ lỗi parse **<5%**, ghi nhận trade-off vào ghi chú Case Study #1 và gắn tag `v0.2-ingest`.

**Architecture:** Tận dụng nguyên khối `ArxivClient`, `DoclingParser`, `MetadataFetcher` và `PaperRepository` có sẵn (*study & adapt*, không viết lại boilerplate). Căn chỉnh service `airflow` trong `compose.yml` (profile `local-airflow`, chạy Apache Airflow 2.10.3 như Dockerfile gốc của repo) để bỏ phụ thuộc container `postgres` cục bộ, đọc trực tiếp `POSTGRESQL_URI` từ `.env`, và gắn persistent volume cho cache model HuggingFace/Docling. Mở rộng nhẹ `fetch_daily_papers` để nhận `dag_run.conf` (`max_results`, `from_date`, `to_date`) phục vụ pilot/backfill, đồng thời cho phép `index_papers_hybrid` bỏ qua an toàn khi chưa cấu hình `JINA_API_KEY` (thuộc phạm vi Tuần 3).

**Tech Stack:** Python 3.12+, Docker Compose (`compose.yml` với `--profile local-airflow`), Apache Airflow 2.10.3 (SQLite metadata DB nội bộ container), arXiv Atom API (`httpx`), Docling (`docling>=2.0.0`, `pypdfium2`), SQLAlchemy + `psycopg2-binary` (nối external PostgreSQL qua `POSTGRESQL_URI`), `pytest`.

**Spec:** [docs/ai-engineer-2027-master-plan.md](../../ai-engineer-2027-master-plan.md) (Task 2 · Tuần 2 · 8–10h).

---

## Global Constraints

- **Quỹ thời gian cứng Tuần 2:** 8–10 giờ (~2 giờ Lý thuyết Just-in-Time về *Document Parsing Theory: OCR vs Layout-aware Parsing* + 6–8 giờ Thực hành).
- **Chế độ Study & Adapt:** Không viết lại `ArxivClient`, `DoclingParser`, `MetadataFetcher` hay `Paper` ORM model; chỉ chỉnh cấu hình, tham số hóa DAG và bổ sung script kiểm chứng.
- **Một nguồn chân lý PostgreSQL:** Airflow ingestion task bắt buộc ghi dữ liệu vào cùng external PostgreSQL (`POSTGRESQL_URI` trong `.env`) mà `api` ở Tuần 1 đang dùng; không khởi chạy container `postgres` cục bộ trừ khi người dùng chủ động bật `--profile local-db`.
- **Tôn trọng Rate Limit & Bản quyền arXiv:** Giữ `ARXIV__RATE_LIMIT_DELAY >= 3.0` giây giữa các request arXiv; tuyệt đối **không** commit hoặc phân phối lại file PDF gốc (`data/arxiv_pdfs/` phải nằm trong `.gitignore`).
- **Exit Gate định lượng Tuần 2:** Có **≥50 bài báo** trong bảng `papers` của PostgreSQL đầy đủ metadata + `sections` (không rỗng); tỷ lệ lỗi parse (`pdf_processed == False`) **<5%**; 0 file PDF trong Git; có ghi chú trade-off CPU vs layout quality của Docling cho Case Study #1; gắn tag `v0.2-ingest`.
- **Định danh & Bản quyền:** Mọi tài liệu ghi chú/Case Study xuất bản đều gắn footer `Made by Anh Tu - Share to be share`.

---

## Review Focus

1. **Airflow ghi nhầm vào container `postgres` cục bộ thay vì external `POSTGRESQL_URI`:** `compose.yml` hiện đang hardcode `POSTGRES_DATABASE_URL=...@postgres:5432/rag_db` và `depends_on: postgres` trong service `airflow`, khiến `api` và `airflow` nhìn vào 2 database khác nhau → *Pinned in Task 1 (`test_airflow_service_uses_external_postgres_and_mounts_docling_cache`).*
2. **DAG `arxiv_paper_ingestion` thất bại ở bước `index_papers_hybrid` do chưa có `JINA_API_KEY` (thuộc Tuần 3):** Task indexing chạy sau `fetch_daily_papers` sẽ ném lỗi khi chưa cấu hình Jina embeddings, làm gãy cả DAG trước khi chạy `generate_daily_report` → *Pinned in Task 2 (`test_index_papers_hybrid_skips_when_flag_or_missing_jina_key`).*
3. **Trigger DAG vào cuối tuần (Thứ 7/Chủ nhật) hoặc ngày ít bài gây `papers_fetched == 0`:** `fetch_daily_papers` hiện cố định chỉ lấy 1 ngày (`yesterday`) và `max_results=15`, không đủ để pilot 10 bài vào cuối tuần hay backfill ≥50 bài → *Pinned in Task 2 (`test_fetch_daily_papers_uses_dag_run_conf_date_range_and_max_results`).*
4. **PDF vượt ngưỡng (`>30` trang hoặc `>20MB`) bị `DoclingParser` trả `None` và lưu `pdf_processed=False`:** Nếu chỉ đếm `COUNT(*)` trên bảng `papers` sẽ tính nhầm bài chưa parse vào mốc 50 bài hoặc bỏ sót bài có `sections == []` → *Pinned in Task 3 (`test_evaluate_ingestion_gate_flags_low_count_or_high_failure_rate`).*
5. **Lỡ commit file PDF gốc từ `data/arxiv_pdfs/` vào Git (vi phạm bản quyền arXiv):** Phải khóa bằng kiểm tra `.gitignore` và `git ls-files data/` trước khi tag → *Pinned in Task 1 (`test_gitignore_blocks_arxiv_pdf_directory`).*

---

## Kiến Trúc Ingestion Pipeline Tuần 2

```mermaid
flowchart LR
    CONF["Trigger DAG<br/>(dag_run.conf:<br/>max_results, from_date,<br/>to_date, skip_indexing)"] --> AF

    subgraph LOCAL["Docker Compose (--profile local-airflow)"]
        AF["Airflow 2.10.3<br/>(arxiv_paper_ingestion)"]
        CACHE[("Volume:<br/>docling_cache")]
        PDFS[("Local Temp:<br/>data/arxiv_pdfs<br/>(gitignored)")]
        AF <--> CACHE
        AF <--> PDFS
    end

    ARXIV["arXiv API<br/>(cs.AI, delay >= 3s)"] -->|"Metadata + PDF"| AF
    AF -->|"DoclingParser<br/>(CPU, max_concurrent=1)"| PG[("External PostgreSQL<br/>(POSTGRESQL_URI)<br/>Table: papers")]
    PG --> VERIFY["scripts/verify_week02_ingestion.py<br/>(>=50 papers, fail rate <5%)"]
```

---

## File Structure

| File | Action | Responsibility |
|---|---|---|
| `compose.yml` | Modify | Cập nhật service `airflow`: bỏ `depends_on: postgres`, bỏ hardcode `POSTGRES_DATABASE_URL` (để dùng `POSTGRESQL_URI` từ `.env`), thêm `HF_HOME` và named volume `docling_cache:/opt/airflow/.cache` để không tải lại model ~1.5GB mỗi lần recreate container. |
| `airflow/requirements-airflow.txt` | Modify | Đảm bảo khai báo tường minh `pydantic-settings>=2.0.0` (được `src/config.py` import khi Airflow khởi chạy task). |
| `airflow/dags/arxiv_ingestion/fetching.py` | Modify | Cho phép `run_paper_ingestion_pipeline(...)` và `fetch_daily_papers(**context)` nhận `max_results`, `from_date`, `to_date`, `process_pdfs` từ `dag_run.conf` (fallback về hành vi mặc định `yesterday` + `arxiv_client.max_results`). |
| `airflow/dags/arxiv_ingestion/indexing.py` | Modify | Cho phép `index_papers_hybrid(**context)` skip an toàn (trả dict có `"skipped": True`) khi `dag_run.conf["skip_indexing"]` bật hoặc `JINA_API_KEY` rỗng. |
| `scripts/verify_week02_ingestion.py` | Create | CLI + hàm thuần truy vấn bảng `papers` trong PostgreSQL, tính thống kê ingestion và kiểm tra Exit Gate (`>=50` bài có `sections`, tỷ lệ lỗi `<5%`). |
| `docs/notes/week-02-docling-tradeoffs.md` | Create | Ghi chú Lý thuyết *Document Parsing Theory* (Definition Anatomy) + bảng số liệu thực đo pilot/full run + phân tích Trade-off Docling CPU vs lựa chọn khác cho Case Study #1. |
| `tests/unit/test_airflow_compose_config.py` | Create | Unit tests khóa cấu hình service `airflow` trong `compose.yml`, `airflow/requirements-airflow.txt` và quy tắc `.gitignore` cho `data/`. |
| `tests/unit/test_ingestion_dag_params.py` | Create | Unit tests khóa hành vi `dag_run.conf` của `fetch_daily_papers` và cơ chế skip an toàn của `index_papers_hybrid`. |
| `tests/unit/test_verify_week02_ingestion.py` | Create | Unit tests khóa logic đánh giá Exit Gate (`evaluate_ingestion_gate`) cho các ca biên. |

---

### Task 1: Căn Chỉnh Airflow Container Với External PostgreSQL & Persistent Docling Cache

**Files:**
- Modify: `compose.yml:102-136` và block `volumes:` cuối file
- Modify: `airflow/requirements-airflow.txt`
- Test: `tests/unit/test_airflow_compose_config.py`

**Interfaces:**
- Consumes: `compose.yml` đã tối ưu profile từ Tuần 1, `.env` chứa `POSTGRESQL_URI`.
- Produces: Service `airflow` trong `compose.yml` chạy độc lập với `--profile local-airflow` (không kéo `postgres` cục bộ), nối thẳng `POSTGRESQL_URI` từ `.env`, mount volume `docling_cache:/opt/airflow/.cache` với `HF_HOME=/opt/airflow/.cache/huggingface`, và có đủ dependency `pydantic-settings`.

**Review Gate:** `yes (Foundation — đảm bảo Airflow dùng đúng external PostgreSQL, không tốn RAM chạy Postgres cục bộ và giữ cache Docling)`

- [ ] **Step 1: Write the failing test `tests/unit/test_airflow_compose_config.py`**

```python
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[2]


def test_airflow_service_uses_external_postgres_and_mounts_docling_cache():
    compose = yaml.safe_load((ROOT / "compose.yml").read_text())
    airflow = compose["services"]["airflow"]

    assert "local-airflow" in airflow.get("profiles", [])
    depends_on = airflow.get("depends_on", {})
    assert "postgres" not in depends_on

    env_items = airflow.get("environment", [])
    env_keys = {item.split("=", 1)[0] for item in env_items}
    assert "POSTGRES_DATABASE_URL" not in env_keys
    assert "HF_HOME" in env_keys

    volumes = airflow.get("volumes", [])
    assert any("docling_cache:/opt/airflow/.cache" in v for v in volumes)
    assert "docling_cache" in compose.get("volumes", {})


def test_airflow_requirements_include_pydantic_settings():
    reqs = (ROOT / "airflow" / "requirements-airflow.txt").read_text().lower()
    assert "pydantic-settings" in reqs


def test_gitignore_blocks_arxiv_pdf_directory():
    gitignore_lines = [
        line.strip()
        for line in (ROOT / ".gitignore").read_text().splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    assert "data/" in gitignore_lines or "data/arxiv_pdfs/" in gitignore_lines
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/unit/test_airflow_compose_config.py -v`
Expected: FAIL on `test_airflow_service_uses_external_postgres_and_mounts_docling_cache` (`postgres` still in `depends_on`, `POSTGRES_DATABASE_URL` still hardcoded) and `test_airflow_requirements_include_pydantic_settings`.

- [ ] **Step 3: Update `compose.yml` and `airflow/requirements-airflow.txt`**

- Trong `compose.yml` (service `airflow`):
  - Xóa block `depends_on: postgres` (Airflow dùng SQLite mặc định cho metadata DB của chính nó và đọc `POSTGRESQL_URI` từ `.env` cho bảng `papers`).
  - Xóa dòng `- POSTGRES_DATABASE_URL=postgresql+psycopg2://rag_user:rag_password@postgres:5432/rag_db` và các biến thừa trỏ local (`OLLAMA_HOST`, `REDIS__HOST`) nếu không cần, giữ `AIRFLOW_HOME=/opt/airflow`, `PYTHONPATH=/opt/airflow/src`, `OPENSEARCH_HOST=http://opensearch:9200`, `OPENSEARCH__HOST=http://opensearch:9200`, và thêm `HF_HOME=/opt/airflow/.cache/huggingface`.
  - Thêm volume `- docling_cache:/opt/airflow/.cache` vào `airflow.volumes` và khai báo `docling_cache:` ở mục `volumes:` cuối file.
  - Đảm bảo `postgres` trong `compose.yml` chỉ còn `profiles: ["local-db"]` (bỏ `"local-airflow"` khỏi `postgres` để `--profile local-airflow` không tự bật container Postgres cục bộ).
- Trong `airflow/requirements-airflow.txt`: thêm `pydantic-settings>=2.0.0,<3.0.0`.

- [ ] **Step 4: Run test and validate compose syntax**

Run: `uv run pytest tests/unit/test_airflow_compose_config.py tests/unit/test_compose_lightweight.py -v && docker compose --profile local-airflow config --services`
Expected: Tất cả pytest PASS; danh sách services từ `docker compose --profile local-airflow config --services` gồm `api`, `opensearch`, `airflow` (không có `postgres`, `redis`, `ollama`, `langfuse*`).

- [ ] **Step 5: Commit**

```bash
git add compose.yml airflow/requirements-airflow.txt tests/unit/test_airflow_compose_config.py
git commit -m "chore(airflow): align airflow container with external postgres and docling cache"
```

---

### Task 2: Tham Số Hóa Airflow DAG (`dag_run.conf`) & Skip Hybrid Indexing An Toàn Ở Tuần 2

**Files:**
- Modify: `airflow/dags/arxiv_ingestion/fetching.py`
- Modify: `airflow/dags/arxiv_ingestion/indexing.py`
- Test: `tests/unit/test_ingestion_dag_params.py`

**Interfaces:**
- Consumes: `MetadataFetcher.fetch_and_process_papers(...)` từ `src/services/metadata_fetcher.py`, `get_settings()` từ `src/config.py`.
- Produces:
  - `run_paper_ingestion_pipeline(target_date: Optional[str] = None, process_pdfs: bool = True, max_results: Optional[int] = None, from_date: Optional[str] = None, to_date: Optional[str] = None) -> dict`
  - `fetch_daily_papers(**context) -> dict`: đọc `dag_run.conf` (`max_results`, `from_date`, `to_date`, `process_pdfs`) khi trigger thủ công; giữ nguyên mặc định `yesterday` khi chạy theo lịch.
  - `index_papers_hybrid(**context) -> dict`: trả về `{"skipped": True, "reason": ..., "papers_processed": 0, "total_chunks_created": 0, "total_chunks_indexed": 0, "total_embeddings_generated": 0}` nếu `dag_run.conf.get("skip_indexing")` là `True` hoặc `get_settings().jina_api_key.strip() == ""`.

**Review Gate:** `no` (gộp kiểm tra cùng Task 3)

- [ ] **Step 1: Write the failing test `tests/unit/test_ingestion_dag_params.py`**

```python
import sys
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
    ti.xcom_push.assert_called_once()


def test_index_papers_hybrid_skips_when_flag_or_missing_jina_key():
    ti = MagicMock()
    dag_run_skip = SimpleNamespace(conf={"skip_indexing": True})

    result_flag = indexing.index_papers_hybrid(dag_run=dag_run_skip, ti=ti)
    assert result_flag["skipped"] is True
    assert result_flag["papers_processed"] == 0

    fake_settings = SimpleNamespace(jina_api_key="")
    with patch.object(indexing, "get_settings", return_value=fake_settings):
        result_no_key = indexing.index_papers_hybrid(dag_run=SimpleNamespace(conf={}), ti=ti)
    assert result_no_key["skipped"] is True
    assert "JINA_API_KEY" in result_no_key["reason"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/unit/test_ingestion_dag_params.py -v`
Expected: FAIL (`fetch_daily_papers` ignores `dag_run.conf` and `index_papers_hybrid` has no `skip_indexing` / `get_settings` guard).

- [ ] **Step 3: Implement `dag_run.conf` support in `fetching.py` and safe skip in `indexing.py`**

- Trong `airflow/dags/arxiv_ingestion/fetching.py`:
  - Cập nhật chữ ký `run_paper_ingestion_pipeline(target_date: Optional[str] = None, process_pdfs: bool = True, max_results: Optional[int] = None, from_date: Optional[str] = None, to_date: Optional[str] = None) -> dict`: dùng `effective_max = max_results or arxiv_client.max_results`, `effective_from = from_date or target_date`, `effective_to = to_date or target_date`.
  - Trong `fetch_daily_papers(**context)`: đọc `conf = getattr(context.get("dag_run"), "conf", None) or {}`; lấy `from_date = conf.get("from_date")`, `to_date = conf.get("to_date")`, `max_results = conf.get("max_results")`, `process_pdfs = conf.get("process_pdfs", True)`; nếu không có `from_date`/`to_date` thì giữ logic tính `target_date` từ `execution_date` hoặc `yesterday`.
- Trong `airflow/dags/arxiv_ingestion/indexing.py`:
  - Import `from src.config import get_settings`.
  - Đầu `index_papers_hybrid(**context)`: kiểm tra `conf = getattr(context.get("dag_run"), "conf", None) or {}`; nếu `conf.get("skip_indexing")` hoặc `not (get_settings().jina_api_key or "").strip()`, push `skipped_stats` vào XCom key `"hybrid_index_stats"` và return ngay trước khi chạm `make_hybrid_indexing_service()`.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/unit/test_ingestion_dag_params.py -v`
Expected: PASS (2/2 tests).

- [ ] **Step 5: Commit**

```bash
git add airflow/dags/arxiv_ingestion/fetching.py airflow/dags/arxiv_ingestion/indexing.py tests/unit/test_ingestion_dag_params.py
git commit -m "feat(airflow): support dag_run.conf backfill params and safe indexing skip"
```

---

### Task 3: Script Kiểm Chứng Ingestion (`scripts/verify_week02_ingestion.py`) & Chạy Pilot 10 Bài Báo

**Files:**
- Create: `scripts/verify_week02_ingestion.py`
- Test: `tests/unit/test_verify_week02_ingestion.py`

**Interfaces:**
- Consumes: `make_database()` từ `src/db/factory.py`, `Paper` từ `src/models/paper.py`, Airflow DAG `arxiv_paper_ingestion` từ Task 1–2.
- Produces:
  - `collect_ingestion_stats(session) -> dict` trả về: `total_papers`, `parsed_papers`, `failed_papers`, `papers_with_sections`, `parse_failure_rate_pct`, `avg_sections_per_paper`, `avg_raw_text_chars`, `failed_arxiv_ids`.
  - `evaluate_ingestion_gate(stats: dict, min_papers: int = 50, max_failure_rate_pct: float = 5.0) -> tuple[bool, list[str]]`.
  - CLI: `uv run python scripts/verify_week02_ingestion.py --min-papers <N> --max-failure-rate 5.0` (exit code `0` nếu đạt gate, `1` nếu không đạt).

**Review Gate:** `yes (Milestone — xác nhận Docling tải model thành công, đo giây/bài trên CPU và tỷ lệ lỗi trước khi nạp 50+ bài)`

- [ ] **Step 1: Write the failing test `tests/unit/test_verify_week02_ingestion.py`**

```python
from scripts.verify_week02_ingestion import evaluate_ingestion_gate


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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/unit/test_verify_week02_ingestion.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'scripts.verify_week02_ingestion'`).

- [ ] **Step 3: Implement `scripts/verify_week02_ingestion.py`**

Cài đặt `collect_ingestion_stats(session) -> dict`, `evaluate_ingestion_gate(stats: dict, min_papers: int = 50, max_failure_rate_pct: float = 5.0) -> tuple[bool, list[str]]` và `main()` dùng `argparse` (`--min-papers`, `--max-failure-rate`, `--json`).
- Một bài báo chỉ được tính vào `papers_with_sections` khi `paper.pdf_processed is True` **và** `isinstance(paper.sections, list) and len(paper.sections) > 0`.
- `parse_failure_rate_pct = round((failed_papers / total_papers) * 100, 2)` (nếu `total_papers == 0` thì trả `100.0`).
- In bảng tóm tắt rõ ràng ra stdout và exit `0` khi `passed=True`, exit `1` khi `passed=False`.

- [ ] **Step 4: Run unit tests to verify they pass**

Run: `uv run pytest tests/unit/test_verify_week02_ingestion.py -v`
Expected: PASS (2/2 tests).

- [ ] **Step 5: Build & khởi chạy Airflow + chạy Pilot 10 bài báo để đo tốc độ Docling CPU**

Run:
```bash
docker compose --profile local-airflow up -d --build
```
Đợi `rag-airflow` healthy (`docker compose ps`), sau đó unpause và trigger DAG **Pilot 10 bài** (lấy khung 14 ngày gần nhất để không trúng ngày cuối tuần 0 bài):
```bash
docker exec rag-airflow airflow dags unpause arxiv_paper_ingestion
docker exec rag-airflow airflow dags trigger arxiv_paper_ingestion \
  --conf '{"max_results": 10, "from_date": "20261206", "to_date": "20261220", "skip_indexing": true}'
```
Theo dõi log tiến độ & RAM thực tế:
```bash
docker stats --no-stream rag-airflow rag-api rag-opensearch
uv run python scripts/verify_week02_ingestion.py --min-papers 8 --max-failure-rate 10.0
```
Expected:
- DAG hoàn thành xanh toàn bộ 5 task (`setup_environment` → `fetch_daily_papers` → `index_papers_hybrid` [skipped] → `generate_daily_report` → `cleanup_temp_files`).
- Ghi nhận thời gian tải model Docling lần đầu, tốc độ trung bình (giây/bài) trên CPU, và mức RAM đỉnh của `rag-airflow`.

- [ ] **Step 6: Commit**

```bash
git add scripts/verify_week02_ingestion.py tests/unit/test_verify_week02_ingestion.py
git commit -m "feat(eval): add week 02 ingestion verification script and pilot gate"
```

---

### Task 4: Chạy Full Ingestion ≥50 Bài Báo, Ghi Nhận Trade-off Case Study #1 & Tag `v0.2-ingest`

**Files:**
- Create: `docs/notes/week-02-docling-tradeoffs.md`

**Interfaces:**
- Consumes: Stack Airflow đã verify ở Task 3 + số liệu thực đo từ `scripts/verify_week02_ingestion.py` và `docker stats`.
- Produces: Corpus **≥50 bài báo** trong external PostgreSQL (tỷ lệ lỗi <5%) + tài liệu `docs/notes/week-02-docling-tradeoffs.md` + Git tag `v0.2-ingest`.

**Review Gate:** `yes (Exit Gate Tuần 2 — xác nhận đủ ≥50 bài báo, lỗi <5%, 0 PDF trong Git)`

- [ ] **Step 1: Trigger DAG nạp full batch ≥50 bài báo `cs.AI`**

Lấy `max_results=60` trong khung 30 ngày gần nhất (dư 10 bài dự phòng cho các bài >30 trang bị Docling skip theo giới hạn `max_pages=30`):
```bash
docker exec rag-airflow airflow dags trigger arxiv_paper_ingestion \
  --conf '{"max_results": 60, "from_date": "20261120", "to_date": "20261220", "skip_indexing": true}'
```
*(Lưu ý: `PaperRepository.upsert` hỗ trợ idempotent theo `arxiv_id`, nên các bài từ lượt pilot 10 bài sẽ không bị nhân đôi. Nếu số bài trong khung 30 ngày hoặc sau khi trừ bài >30 trang chưa đủ 50, mở rộng `from_date` lùi thêm 15–30 ngày và chạy bổ sung.)*

- [ ] **Step 2: Kiểm chứng Exit Gate Tuần 2 trên PostgreSQL & Git**

Run:
```bash
uv run python scripts/verify_week02_ingestion.py --min-papers 50 --max-failure-rate 5.0
git ls-files data/
docker stats --no-stream rag-airflow rag-api rag-opensearch
```
Expected:
- `verify_week02_ingestion.py` exit `0`: `papers_with_sections >= 50` và `parse_failure_rate_pct < 5.0`.
- `git ls-files data/` trả về rỗng (0 file PDF bị theo dõi bởi Git).

- [ ] **Step 3: Viết ghi chú Lý thuyết & Trade-off vào `docs/notes/week-02-docling-tradeoffs.md`**

Cấu trúc tài liệu chuẩn sư phạm (dùng làm tư liệu gốc cho Case Study #1 ở Tuần 5):
1. **Document Parsing Theory (Definition Anatomy):** Định nghĩa chuẩn học thuật về *Layout-aware Document Parsing*, giải phẫu từng thành phần (Reading Order, Structural Elements, Table Structure Recognition) và **Root Cause Analysis** vì sao naive PDF text extraction (`pypdf`/OCR thuần) làm gãy chunking & hallucinate câu trả lời trong RAG.
2. **Số Liệu Thực Đo (Pilot 10 bài vs Full ≥50 bài):** Bảng kết quả từ `verify_week02_ingestion.py` + thời gian tải model lần đầu + tốc độ giây/bài trên CPU Mac + RAM đỉnh `rag-airflow` + danh sách/nguyên nhân các bài lỗi hoặc bị skip (`>30` trang / `>20MB`).
3. **Phân Tích Trade-off:** Bảng so sánh *Docling CPU (`do_ocr=False, do_table_structure=True`)* vs *PyPDF/PyMuPDF* vs *Docling GPU / Cloud Vision API* theo 4 trục: Chất lượng giữ cấu trúc, Tốc độ/Throughput, Chi phí hạ tầng, và Data Residency.
4. **Footer bắt buộc:** `Made by Anh Tu - Share to be share`.

- [ ] **Step 4: Chạy toàn bộ test suite, Commit & Tag `v0.2-ingest`**

Run:
```bash
uv run pytest tests/unit/test_airflow_compose_config.py tests/unit/test_ingestion_dag_params.py tests/unit/test_verify_week02_ingestion.py tests/unit/test_compose_lightweight.py -v
git add docs/notes/week-02-docling-tradeoffs.md
git commit -m "docs(week-02): record Docling CPU vs layout trade-offs and ingestion metrics"
git tag -a v0.2-ingest -m "Week 02 complete: >=50 arXiv papers ingested via Docling + Airflow (<5% error rate)"
```
Expected: Toàn bộ unit tests PASS; `git tag -l v0.2-ingest` hiển thị `v0.2-ingest`.

---

*Made by Anh Tu - Share to be share*

