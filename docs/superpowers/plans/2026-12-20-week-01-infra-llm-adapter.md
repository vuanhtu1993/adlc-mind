# Week 01: Ultra-Lightweight Infrastructure & Multi-Provider LLM Adapter Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development, batched-subagent-dev, or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Tận dụng tối đa các hạ tầng đã cấu hình sẵn trong `.env` (`POSTGRESQL_URI`, `REDIS_URL`, `LANGFUSE_BASE_URL`, `HIVE_*` cho DeepSeek harness và `STU_ANTHROPIC_*` cho Anthropic trên STU platform) để dựng Docker stack siêu nhẹ trên nền `jamwithai/production-agentic-rag-course`, xây dựng `LLMClient` đa giao thức (`hive` OpenAI-compatible & `stu` Anthropic Messages API), và chạy qua smoke test FastAPI + kiểm tra kết nối DB/Redis với tag `v0.1-infra`.

**Architecture:** Áp dụng chế độ *study & adapt* repo `jamwithai/production-agentic-rag-course`: đưa toàn bộ service nặng hoặc đã có managed service (`ollama`, `langfuse*`, `postgres`, `redis`) vào Docker Compose optional `profiles` để máy Mac mặc định chỉ chạy **OpenSearch + FastAPI App** (nối ra `POSTGRESQL_URI`, `REDIS_URL`, `LANGFUSE_BASE_URL` bên ngoài). Tầng LLM (`src/services/llm/provider.py`) cung cấp giao diện thống nhất `LLMClient.complete(...)` phía sau có 2 backend adapter (`HiveOpenAIAdapter` cho DeepSeek harness và `StuAnthropicAdapter` cho STU Anthropic), chuyển đổi hoàn toàn qua biến `LLM_PROVIDER=hive|stu` (mặc định `hive`), đồng thời chuẩn bị sẵn cặp model khác họ (DeepSeek sinh + Claude chấm) để chống *Self-Preference Bias* ở Phase 2.

**Tech Stack:** Python 3.12+, Docker Compose (`compose.yml`), FastAPI, Pydantic v2, `openai` SDK (cho Hive/DeepSeek), `anthropic` SDK (cho STU platform), SQLAlchemy / `psycopg` (cho `POSTGRESQL_URI`), `redis` Python client (cho `REDIS_URL`), PyYAML, `pytest`, `httpx`, Langfuse Cloud.

**Spec:** [docs/ai-engineer-2027-master-plan.md](../../ai-engineer-2027-master-plan.md) (Task 1 · Tuần 1 · 8–10h + cấu hình thực tế từ `.env`: external PostgreSQL, external Redis, Langfuse Cloud, Hive DeepSeek & STU Anthropic).

---

## Global Constraints

- **Quỹ thời gian cứng Tuần 1:** 8–10 giờ (~2 giờ Lý thuyết Just-in-Time về *LLM Inference Fundamentals: Tokenization, Context Window, Temperature/Top-p, Structured Outputs, KV Cache & Prompt Caching* + 6–8 giờ Thực hành).
- **Không hardcode model ID hay URL provider:** Mọi thông số đọc từ các biến môi trường sẵn có trong `.env`:
  - **Hive (DeepSeek harness):** `HIVE_BASE_URL`, `HIVE_API_KEY`, `HIVE_MODEL`
  - **STU (Anthropic platform):** `STU_ANTHROPIC_BASE_URL`, `STU_ANTHROPIC_API_KEY`, `STU_ANTHROPIC_AUTH_TOKEN`, `STU_ANTHROPIC_MODEL` (và các alias `STU_ANTHROPIC_DEFAULT_OPUS_MODEL`, `STU_ANTHROPIC_DEFAULT_SONNET_MODEL`, `STU_ANTHROPIC_DEFAULT_HAIKU_MODEL`)
  - **External Services:** `POSTGRESQL_URI`, `REDIS_URL`, `LANGFUSE_BASE_URL`, `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`
  - **Runtime switches:** `LLM_PROVIDER=hive|stu` (mặc định `hive`), `LLM_THINKING=on|off` (mặc định `off`).
- **Data Residency & Bảo mật Secret tuyệt đối:** DeepSeek/Hive chỉ dùng cho dữ liệu public/mock/demo; tuyệt đối không commit `.env` và không bao giờ in giá trị `HIVE_API_KEY`, `STU_ANTHROPIC_API_KEY`, `STU_ANTHROPIC_AUTH_TOKEN`, `POSTGRESQL_URI`, `REDIS_URL` hay `LANGFUSE_SECRET_KEY` ra log/HTTP response.
- **Docker Compose siêu nhẹ mặc định:** `docker compose up -d` không tự chạy `ollama`, `langfuse*`, `postgres` hay `redis` (tất cả đưa vào optional `profiles`: `local-llm`, `local-langfuse`, `local-db`), chỉ chạy core local services cần thiết (OpenSearch + FastAPI).
- **Mục tiêu khởi động:** Toàn bộ core services healthcheck xanh + nối thông external PostgreSQL & Redis trong ≤15 phút; ghi nhận RAM thực tế bằng `docker stats --no-stream`.
- **Định danh & Bản quyền:** Gắn footer `Made by Anh Tu - Share to be share` trên tài liệu xuất bản.

---

## Review Focus

1. **Thiếu biến môi trường bắt buộc cho provider đang chọn (`HIVE_*` khi `provider="hive"`, hoặc `STU_ANTHROPIC_*` khi `provider="stu"`):** Phải fail-fast với `ValueError` nêu rõ tên biến thiếu, không âm thầm fallback sang model hardcode → *Pinned in Task 3 (`test_config_raises_on_missing_hive_or_stu_env`).*
2. **Xung đột Thinking Mode với `temperature` và mất `reasoning_content` trên Hive/DeepSeek multi-turn tool calls:** Khi `thinking=True` ở profile `hive`, không gửi `temperature` và giữ nguyên `reasoning_content` trong `build_assistant_message()` → *Pinned in Task 3 (`test_hive_thinking_mode_omits_temperature_and_preserves_reasoning`).*
3. **Khác biệt xác thực & chuẩn hóa message giữa STU Anthropic và OpenAI format:** STU platform dùng `STU_ANTHROPIC_BASE_URL` + `api_key` / `auth_token`, và Anthropic Messages API tách riêng `system` prompt ra khỏi mảng `messages` → *Pinned in Task 3 (`test_stu_anthropic_extracts_system_prompt_and_uses_base_url`).*
4. **Rò rỉ secret (API key, auth token, mật khẩu DB/Redis) qua Git hoặc exception upstream:** `.env` phải nằm trong `.gitignore`, `.env.example` chỉ chứa placeholder, và `LLMProviderError` phải che mọi secret trước khi trả ra FastAPI → *Pinned in Task 2 (`test_gitignore_and_env_example_match_configured_resources`) và Task 3 (`test_provider_error_redacts_all_secrets`).*
5. **Khác biệt scheme `POSTGRESQL_URI` (`postgres://` vs `postgresql://`) và lỗi kết nối external DB/Redis/LLM làm crash FastAPI với 500 thô:** Hàm chuẩn hóa URI phải xử lý an toàn `postgres://` → `postgresql://` mà không làm lộ mật khẩu khi lỗi, và smoke endpoints trả về HTTP `502`/`503` JSON sạch → *Pinned in Task 4 (`test_normalize_postgres_uri` và `test_smoke_endpoint_returns_502_on_provider_error`).*

---

## File Structure

| File | Action | Responsibility |
|---|---|---|
| `docs/provider-notes.md` | Create | Ghi chú xác minh Hive (DeepSeek), STU (Anthropic), Langfuse Cloud, external Postgres/Redis, và bảng RAM thực đo (`docker stats`). |
| `compose.yml` | Modify | Đưa `ollama` (`local-llm`), `langfuse*` (`local-langfuse`), `postgres` & `redis` (`local-db`) vào optional `profiles`; truyền `POSTGRESQL_URI`, `REDIS_URL`, `LANGFUSE_BASE_URL`, `HIVE_*`, `STU_ANTHROPIC_*` vào service `api`. |
| `.env.example` | Modify / Create | Khai báo đủ đúng bộ biến môi trường thực tế trong `.env` với giá trị placeholder an toàn. |
| `.gitignore` | Modify / Verify | Đảm bảo `.env`, `.venv/`, `__pycache__/`, `.pytest_cache/` bị bỏ qua bởi Git. |
| `src/config/connections.py` | Create | Chuẩn hóa `POSTGRESQL_URI` (xử lý `postgres://` → `postgresql://`), `REDIS_URL`, và map tương thích `LANGFUSE_BASE_URL` ↔ `LANGFUSE_HOST`. |
| `src/services/llm/__init__.py` | Create | Export public symbols (`LLMConfig`, `LLMResponse`, `LLMProviderError`, `LLMClient`). |
| `src/services/llm/provider.py` | Create | Multi-provider `LLMClient` hỗ trợ `provider="hive"` (OpenAI-compatible) và `provider="stu"` (Anthropic Messages API), thinking mode, tool calling, và redaction secret. |
| `src/routers/llm_smoke.py` | Create | FastAPI router với `POST /api/v1/llm/smoke` (chọn `provider: "hive" | "stu"`) và `GET /api/v1/infra/health` (kiểm tra ping external Postgres + Redis + OpenSearch). |
| `src/main.py` | Modify | Mount `llm_smoke` router vào ứng dụng FastAPI hiện có của repo. |
| `tests/unit/test_compose_lightweight.py` | Create | Unit tests khóa cấu hình `compose.yml` profiles, `.env.example` và `.gitignore`. |
| `tests/unit/test_llm_provider.py` | Create | Unit tests cho `LLMConfig`, `Hive` adapter, `STU Anthropic` adapter và redaction secret. |
| `tests/integration/test_llm_smoke_endpoint.py` | Create | Integration tests cho `POST /api/v1/llm/smoke`, `GET /api/v1/infra/health` và `normalize_postgres_uri`. |

---

## Kiến Trúc Hạ Tầng Tuần 1 (Sau Khi Tận Dụng Managed Resources)

```mermaid
flowchart LR
    ENV[".env<br/>(HIVE_*, STU_ANTHROPIC_*,<br/>POSTGRESQL_URI, REDIS_URL,<br/>LANGFUSE_BASE_URL)"] --> APP

    subgraph LOCAL["Docker Compose Default trên Mac (Siêu nhẹ ~2-3GB RAM)"]
        APP["FastAPI App<br/>(src/main.py + LLMClient)"]
        OS["OpenSearch 2.19"]
        APP --> OS
    end

    subgraph EXTERNAL["External / Managed Services (0 MB local RAM)"]
        PG[("PostgreSQL<br/>(POSTGRESQL_URI)")]
        RD[("Redis<br/>(REDIS_URL)")]
        LF["Langfuse Cloud<br/>(LANGFUSE_BASE_URL)"]
        HIVE["Hive Gateway<br/>(DeepSeek Harness)"]
        STU["STU Platform<br/>(Anthropic Claude)"]
    end

    APP --> PG
    APP --> RD
    APP -.-> LF
    APP -->|"provider=hive"| HIVE
    APP -->|"provider=stu"| STU
```

---

### Task 1: Bootstrap Repo Gốc `jamwithai` & Xác Minh Kết Nối Hive / STU / External Services

**Files:**
- Create: `docs/provider-notes.md`
- Verify: `compose.yml`, `pyproject.toml`, `.gitignore`

**Interfaces:**
- Consumes: Repo gốc `https://github.com/jamwithai/production-agentic-rag-course` (MIT License) và các biến môi trường đã cấu hình trong `.env`.
- Produces: Workspace Git hợp lệ chứa mã nguồn nền `jamwithai` (bảo toàn `docs/` và `.env` hiện có) + `docs/provider-notes.md`.

**Review Gate:** `no` (gộp kiểm tra cùng Task 2)

- [ ] **Step 1: Xác minh Xcode Command Line Tools, Git, Python và Docker trên macOS**

Run: `git --version && python3 --version && docker --version`
Expected: Trả về phiên bản hợp lệ cho cả 3 công cụ (`Python 3.12+`). *(Nếu `git` báo lỗi `xcode-select`, cài/trỏ lại Xcode CLT trước khi sang Step 2.)*

- [ ] **Step 2: Fork & kéo mã nguồn `jamwithai/production-agentic-rag-course` vào workspace**

Kéo nhánh `main` từ fork cá nhân vào workspace, bảo toàn nguyên vẹn thư mục `docs/` và file `.env` hiện có.
Run: `ls -la compose.yml src/main.py docs/ai-engineer-2027-master-plan.md .env`
Expected: Tất cả file tồn tại; `git status` không theo dõi `.env`.

- [ ] **Step 3: Lập hồ sơ xác minh kỹ thuật vào `docs/provider-notes.md`**

Ghi rõ các thông số thực tế (tuyệt đối không ghi giá trị API key/mật khẩu):
1. **Hive (DeepSeek harness):** `HIVE_BASE_URL` hỗ trợ chuẩn OpenAI `/chat/completions`, `HIVE_MODEL` hiện dùng, xác minh hỗ trợ tool calling và `reasoning_content`.
2. **STU Platform (Anthropic):** `STU_ANTHROPIC_BASE_URL`, xác minh cơ chế auth (`STU_ANTHROPIC_API_KEY` vs `STU_ANTHROPIC_AUTH_TOKEN`), phân tầng model (`OPUS` / `SONNET` / `HAIKU`) — ghi chú dự kiến dùng Claude trên STU làm `JUDGE_MODEL` ở Phase 2 để triệt tiêu *Self-Preference Bias*.
3. **External Services:** Xác minh loại kết nối của `POSTGRESQL_URI` (SSL mode nếu cloud), `REDIS_URL` (`redis://` vs `rediss://`), và `LANGFUSE_BASE_URL` (Free Tier Hobby Plan: 50k units/tháng).
4. **Quy tắc Data Residency:** Hive/DeepSeek chỉ dùng dữ liệu public/mock/demo.
5. Chừa mục `## Local RAM Baseline (docker stats)` để điền số liệu ở Task 4.

- [ ] **Step 4: Commit**

```bash
git add docs/provider-notes.md
git commit -m "docs: document Hive, STU Anthropic, and external resource architecture"
```

---

### Task 2: Tối Ưu `compose.yml` Siêu Nhẹ (Optional Profiles) & Chuẩn Hóa `.env.example`

**Files:**
- Modify: `compose.yml`
- Modify: `.env.example`
- Modify: `.gitignore`
- Test: `tests/unit/test_compose_lightweight.py`

**Interfaces:**
- Consumes: `compose.yml` gốc từ Task 1.
- Produces:
  - `compose.yml` chỉ khởi chạy mặc định OpenSearch + FastAPI (đưa `ollama` vào `local-llm`, `langfuse*`/`clickhouse`/`minio` vào `local-langfuse`, `postgres` & `redis` vào `local-db`).
  - `.env.example` đồng bộ 100% tên biến với `.env` của anh (`REDIS_URL`, `POSTGRESQL_URI`, `LANGFUSE_*`, `HIVE_*`, `STU_ANTHROPIC_*`, `LLM_PROVIDER`, `LLM_THINKING`).

**Review Gate:** `yes (Foundation — xác nhận stack mặc định siêu nhẹ và tuyệt đối không lộ secret)`

- [ ] **Step 1: Write the failing test `tests/unit/test_compose_lightweight.py`**

```python
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[2]


def test_compose_default_services_exclude_heavy_and_externalized_services():
    compose_data = yaml.safe_load((ROOT / "compose.yml").read_text(encoding="utf-8"))
    services = compose_data.get("services", {})
    default_services = [
        name for name, cfg in services.items() if not cfg.get("profiles")
    ]
    gated = (
        "ollama",
        "postgres",
        "redis",
        "langfuse",
        "langfuse-web",
        "langfuse-worker",
        "clickhouse",
        "minio",
    )
    for svc in gated:
        assert svc not in default_services, f"{svc} must be gated behind an optional profile"


def test_gitignore_and_env_example_match_configured_resources():
    gitignore_lines = [
        line.strip()
        for line in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    ]
    assert ".env" in gitignore_lines

    env_example = (ROOT / ".env.example").read_text(encoding="utf-8")
    required_keys = [
        "REDIS_URL=",
        "POSTGRESQL_URI=",
        "LANGFUSE_BASE_URL=",
        "LANGFUSE_PUBLIC_KEY=",
        "LANGFUSE_SECRET_KEY=",
        "HIVE_BASE_URL=",
        "HIVE_API_KEY=",
        "HIVE_MODEL=",
        "STU_ANTHROPIC_BASE_URL=",
        "STU_ANTHROPIC_API_KEY=",
        "STU_ANTHROPIC_AUTH_TOKEN=",
        "STU_ANTHROPIC_MODEL=",
        "LLM_PROVIDER=",
        "LLM_THINKING=",
    ]
    for key in required_keys:
        assert key in env_example, f"Missing {key} in .env.example"
    for forbidden in ("sk-ant-", "sk-lf-", "pk-lf-live"):
        assert forbidden not in env_example
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/unit/test_compose_lightweight.py -v`
Expected: FAIL vì `compose.yml` gốc chạy mặc định `ollama`, `postgres` và `.env.example` chưa có các biến `HIVE_*`, `STU_ANTHROPIC_*`, `POSTGRESQL_URI`.

- [ ] **Step 3: Cập nhật `compose.yml`, `.env.example` và `.gitignore`**

- Trong `compose.yml`:
  - Gắn `profiles: ["local-llm"]` cho `ollama` (và `ollama-init` nếu có).
  - Gắn `profiles: ["local-db"]` cho `postgres` và `redis` (nếu có); bỏ `depends_on` cứng từ `api` sang `postgres`/`redis`/`ollama` vì `api` nối trực tiếp tới `POSTGRESQL_URI` và `REDIS_URL` từ `.env`.
  - Gắn `profiles: ["local-langfuse"]` cho mọi service `langfuse*` / `clickhouse` / `minio` (nếu có).
  - Truyền `env_file: [.env]` vào service `api`.
- Trong `.env.example`: liệt kê đủ toàn bộ các biến trong `required_keys` với giá trị placeholder.
- Trong `.gitignore`: đảm bảo có `.env`.

- [ ] **Step 4: Run tests & validate `docker compose config`**

Run: `pytest tests/unit/test_compose_lightweight.py -v && docker compose config --services`
Expected: `pytest` PASS 2/2; `docker compose config --services` chỉ hiển thị core local services (như `opensearch`, `api`...).

- [ ] **Step 5: Commit**

```bash
git add compose.yml .env.example .gitignore tests/unit/test_compose_lightweight.py
git commit -m "chore: gate ollama and externalized db/redis/langfuse behind docker compose profiles"
```

---

### Task 3: Multi-Provider `LLMClient` (Hive DeepSeek + STU Anthropic) (`src/services/llm/provider.py`)

**Files:**
- Create: `src/services/llm/__init__.py`
- Create: `src/services/llm/provider.py`
- Test: `tests/unit/test_llm_provider.py`

**Interfaces:**
- Consumes: Biến môi trường `LLM_PROVIDER` (`hive` | `stu`, mặc định `hive`), `LLM_THINKING` (`on` | `off`, mặc định `off`), `HIVE_BASE_URL`, `HIVE_API_KEY`, `HIVE_MODEL`, `STU_ANTHROPIC_BASE_URL`, `STU_ANTHROPIC_API_KEY`, `STU_ANTHROPIC_AUTH_TOKEN`, `STU_ANTHROPIC_MODEL`.
- Produces:
  - `LLMConfig.from_env(provider: str | None = None, env: Mapping[str, str] | None = None) -> LLMConfig`
  - `LLMResponse(content: str, reasoning_content: str | None, tool_calls: list[dict[str, Any]], model: str, provider: str, usage: dict[str, int])`
  - `LLMProviderError(Exception)`
  - `LLMClient(config: LLMConfig, sdk_client: Any | None = None)`
  - `LLMClient.complete(messages: list[dict[str, Any]], thinking: bool | None = None, tools: list[dict[str, Any]] | None = None, temperature: float | None = None, max_tokens: int = 1024) -> LLMResponse`
  - `LLMClient.build_assistant_message(response: LLMResponse) -> dict[str, Any]`

**Review Gate:** `yes (Core Interface — hỗ trợ cả DeepSeek harness và STU Claude cho toàn bộ Phase 1–3)`

- [ ] **Step 1: Write the failing unit tests in `tests/unit/test_llm_provider.py`**

```python
from types import SimpleNamespace
import pytest
from src.services.llm.provider import LLMClient, LLMConfig, LLMProviderError


def test_config_raises_on_missing_hive_or_stu_env():
    with pytest.raises(ValueError, match="HIVE_API_KEY"):
        LLMConfig.from_env("hive", {"HIVE_BASE_URL": "https://hive.example/v1", "HIVE_MODEL": "deepseek-chat"})

    with pytest.raises(ValueError, match="STU_ANTHROPIC_BASE_URL"):
        LLMConfig.from_env("stu", {"STU_ANTHROPIC_API_KEY": "k", "STU_ANTHROPIC_MODEL": "claude-sonnet"})


def test_hive_thinking_mode_omits_temperature_and_preserves_reasoning():
    captured = {}

    class FakeCompletions:
        def create(self, **kwargs):
            captured.update(kwargs)
            tc = SimpleNamespace(
                id="call_1",
                type="function",
                function=SimpleNamespace(name="search", arguments='{"q":"rag"}'),
            )
            msg = SimpleNamespace(content="", reasoning_content="chain of thought", tool_calls=[tc])
            usage = SimpleNamespace(prompt_tokens=12, completion_tokens=8, total_tokens=20)
            return SimpleNamespace(model="deepseek-reasoner", choices=[SimpleNamespace(message=msg)], usage=usage)

    fake_sdk = SimpleNamespace(chat=SimpleNamespace(completions=FakeCompletions()))
    cfg = LLMConfig(
        provider="hive",
        base_url="https://hive.example/v1",
        api_key="hive-secret",
        model="deepseek-reasoner",
        thinking_default=True,
    )
    client = LLMClient(cfg, sdk_client=fake_sdk)
    resp = client.complete(
        messages=[{"role": "user", "content": "hi"}],
        thinking=True,
        tools=[{"type": "function", "function": {"name": "search"}}],
        temperature=0.7,
    )
    assert "temperature" not in captured
    assert resp.provider == "hive"
    assert resp.reasoning_content == "chain of thought"
    assert resp.tool_calls[0]["id"] == "call_1"

    assistant_msg = client.build_assistant_message(resp)
    assert assistant_msg["reasoning_content"] == "chain of thought"
    assert assistant_msg["tool_calls"][0]["id"] == "call_1"


def test_stu_anthropic_extracts_system_prompt_and_uses_base_url():
    captured = {}

    class FakeMessages:
        def create(self, **kwargs):
            captured.update(kwargs)
            block = SimpleNamespace(type="text", text="hello from claude")
            usage = SimpleNamespace(input_tokens=10, output_tokens=4)
            return SimpleNamespace(model="claude-sonnet-4", content=[block], usage=usage)

    fake_sdk = SimpleNamespace(messages=FakeMessages())
    cfg = LLMConfig(
        provider="stu",
        base_url="https://stu.example",
        api_key="stu-key",
        auth_token="stu-token",
        model="claude-sonnet-4",
        thinking_default=False,
    )
    client = LLMClient(cfg, sdk_client=fake_sdk)
    resp = client.complete(
        messages=[
            {"role": "system", "content": "You are concise."},
            {"role": "user", "content": "ping"},
        ],
        temperature=0.2,
    )
    assert captured["system"] == "You are concise."
    assert captured["messages"] == [{"role": "user", "content": "ping"}]
    assert captured["temperature"] == 0.2
    assert resp.provider == "stu"
    assert resp.content == "hello from claude"
    assert resp.usage == {"prompt_tokens": 10, "completion_tokens": 4, "total_tokens": 14}


def test_provider_error_redacts_all_secrets():
    api_key = "secret-api-key-999"
    auth_token = "secret-auth-token-888"

    class FailingMessages:
        def create(self, **kwargs):
            raise RuntimeError(f"401 failed with {api_key} and {auth_token}")

    fake_sdk = SimpleNamespace(messages=FailingMessages())
    cfg = LLMConfig(
        provider="stu",
        base_url="https://stu.example",
        api_key=api_key,
        auth_token=auth_token,
        model="claude-sonnet-4",
    )
    client = LLMClient(cfg, sdk_client=fake_sdk)
    with pytest.raises(LLMProviderError) as exc_info:
        client.complete(messages=[{"role": "user", "content": "hi"}])
    assert api_key not in str(exc_info.value)
    assert auth_token not in str(exc_info.value)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/unit/test_llm_provider.py -v`
Expected: FAIL với `ModuleNotFoundError: No module named 'src.services.llm'`.

- [ ] **Step 3: Implement `src/services/llm/provider.py` và `src/services/llm/__init__.py`**

Triển khai theo đúng signature ở mục **Interfaces**:
- Khi `provider == "hive"`: dùng `openai.OpenAI(base_url=config.base_url, api_key=config.api_key, timeout=config.timeout_seconds)`. Bỏ `temperature` khi `use_thinking=True`; trích xuất `reasoning_content` và `tool_calls`.
- Khi `provider == "stu"`: dùng `anthropic.Anthropic(base_url=config.base_url, api_key=config.api_key, auth_token=config.auth_token, timeout=config.timeout_seconds)`. Tách các message `role == "system"` thành tham số `system` riêng của Anthropic Messages API; nối các block `type == "text"` thành `content`, `type == "thinking"` thành `reasoning_content`, và `type == "tool_use"` thành `tool_calls`; chuẩn hóa `usage` về `prompt_tokens`, `completion_tokens`, `total_tokens`.
- Bọc mọi exception từ SDK vào `LLMProviderError` sau khi thay thế cả `api_key` và `auth_token` bằng `"[REDACTED]"`.
- Thêm `anthropic` vào `pyproject.toml` (nếu chưa có).

- [ ] **Step 4: Run unit tests to verify all pass**

Run: `pytest tests/unit/test_llm_provider.py -v`
Expected: PASS 4/4.

- [ ] **Step 5: Commit**

```bash
git add pyproject.toml src/services/llm/__init__.py src/services/llm/provider.py tests/unit/test_llm_provider.py
git commit -m "feat(llm): add dual-provider LLMClient supporting Hive DeepSeek and STU Anthropic"
```

---

### Task 4: Chuẩn Hóa Kết Nối External DB/Redis, FastAPI Smoke Endpoints & Tag `v0.1-infra`

**Files:**
- Create: `src/config/connections.py`
- Create: `src/routers/llm_smoke.py`
- Modify: `src/main.py`
- Modify: `docs/provider-notes.md`
- Test: `tests/integration/test_llm_smoke_endpoint.py`

**Interfaces:**
- Consumes: `LLMClient`, `LLMConfig`, `LLMProviderError`, `LLMResponse` từ Task 3; `POSTGRESQL_URI`, `REDIS_URL`, `LANGFUSE_BASE_URL` từ `.env`.
- Produces:
  - `normalize_postgres_uri(uri: str) -> str` và `get_langfuse_host(env: Mapping[str, str] | None = None) -> str | None` trong `src/config/connections.py`
  - `POST /api/v1/llm/smoke` nhận `SmokeRequest(prompt: str, provider: Literal["hive", "stu"] | None = None, thinking: bool = False)` → trả `SmokeResponse(provider: str, model: str, content: str, usage: dict[str, int])` (hoặc HTTP `502` JSON khi `LLMProviderError`)
  - `GET /api/v1/infra/health` → trả trạng thái ping `{"postgres": "ok"|"error", "redis": "ok"|"error", "langfuse_host_configured": bool}` (tuyệt đối không trả chuỗi URI/password).

**Review Gate:** `yes (Week 1 Milestone — Exit Gate v0.1-infra)`

- [ ] **Step 1: Write the failing tests in `tests/integration/test_llm_smoke_endpoint.py`**

```python
from fastapi.testclient import TestClient
from src.config.connections import get_langfuse_host, normalize_postgres_uri
from src.services.llm.provider import LLMProviderError, LLMResponse
from src.main import app
from src.routers.llm_smoke import get_llm_client_factory


class _StubClient:
    def __init__(self, provider: str):
        self.provider = provider

    def complete(self, messages, thinking=None, tools=None, temperature=None, max_tokens=1024):
        return LLMResponse(
            content=f"{self.provider}:{messages[-1]['content']}",
            reasoning_content=None,
            tool_calls=[],
            model="test-model",
            provider=self.provider,
            usage={"prompt_tokens": 5, "completion_tokens": 3, "total_tokens": 8},
        )


class _FailingClient:
    def complete(self, messages, thinking=None, tools=None, temperature=None, max_tokens=1024):
        raise LLMProviderError("upstream timeout")


def test_normalize_postgres_uri_and_langfuse_host():
    assert normalize_postgres_uri("postgres://user:pass@host:5432/db") == "postgresql://user:pass@host:5432/db"
    assert normalize_postgres_uri("postgresql://user:pass@host:5432/db") == "postgresql://user:pass@host:5432/db"
    assert get_langfuse_host({"LANGFUSE_BASE_URL": "https://cloud.langfuse.com"}) == "https://cloud.langfuse.com"


def test_smoke_endpoint_supports_switching_hive_and_stu():
    app.dependency_overrides[get_llm_client_factory] = lambda: (lambda p: _StubClient(p or "hive"))
    try:
        client = TestClient(app)
        r1 = client.post("/api/v1/llm/smoke", json={"prompt": "ping", "provider": "hive"})
        r2 = client.post("/api/v1/llm/smoke", json={"prompt": "ping", "provider": "stu"})
        assert r1.status_code == 200 and r1.json()["content"] == "hive:ping"
        assert r2.status_code == 200 and r2.json()["content"] == "stu:ping"
    finally:
        app.dependency_overrides.clear()


def test_smoke_endpoint_returns_502_on_provider_error():
    app.dependency_overrides[get_llm_client_factory] = lambda: (lambda _p: _FailingClient())
    try:
        client = TestClient(app)
        res = client.post("/api/v1/llm/smoke", json={"prompt": "ping", "provider": "hive"})
        assert res.status_code == 502
        assert "upstream timeout" in res.json()["detail"]
    finally:
        app.dependency_overrides.clear()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/integration/test_llm_smoke_endpoint.py -v`
Expected: FAIL với `ModuleNotFoundError`.

- [ ] **Step 3: Implement `src/config/connections.py`, `src/routers/llm_smoke.py` và mount vào `src/main.py`**

- `src/config/connections.py`: triển khai `normalize_postgres_uri(uri)` (chuyển prefix `postgres://` sang `postgresql://` để tương thích SQLAlchemy 2.x) và `get_langfuse_host(env)` (ưu tiên `LANGFUSE_BASE_URL`, fallback `LANGFUSE_HOST`).
- `src/routers/llm_smoke.py`: triển khai `POST /api/v1/llm/smoke` và `GET /api/v1/infra/health` (ping thử `SELECT 1` trên `POSTGRESQL_URI` và `PING` trên `REDIS_URL` với timeout 3s, chỉ trả `"ok"` / `"error"`).
- `src/main.py`: gắn `app.include_router(llm_smoke.router)`.

- [ ] **Step 4: Run toàn bộ test suite**

Run: `pytest tests/unit/test_compose_lightweight.py tests/unit/test_llm_provider.py tests/integration/test_llm_smoke_endpoint.py -v`
Expected: PASS 9/9.

- [ ] **Step 5: Khởi chạy Docker Compose siêu nhẹ, đo RAM & chạy live smoke test cả 2 provider (`hive` + `stu`)**

Run:
```bash
docker compose up --build -d
docker compose ps
docker stats --no-stream
```
Expected: Chỉ các core local services chạy xanh trong ≤15 phút (không có `ollama`, `postgres`, `redis`, `langfuse*` local).

Chạy live verification qua FastAPI:
```bash
curl -sS http://localhost:8000/api/v1/infra/health
curl -sS -X POST http://localhost:8000/api/v1/llm/smoke -H "Content-Type: application/json" -d '{"prompt": "Reply with exactly: HIVE_OK", "provider": "hive"}'
curl -sS -X POST http://localhost:8000/api/v1/llm/smoke -H "Content-Type: application/json" -d '{"prompt": "Reply with exactly: STU_OK", "provider": "stu"}'
```
Expected: `infra/health` báo `postgres: "ok"`, `redis: "ok"`, `langfuse_host_configured: true`; cả 2 lệnh smoke test trả HTTP `200` với `HIVE_OK` và `STU_OK`.

Ghi bảng `docker stats --no-stream` vào `docs/provider-notes.md`.

- [ ] **Step 6: Commit & Tag `v0.1-infra`**

```bash
git add src/config/connections.py src/routers/llm_smoke.py src/main.py tests/integration/test_llm_smoke_endpoint.py docs/provider-notes.md
git commit -m "feat(api): add external infra healthcheck and dual-provider LLM smoke endpoint"
git tag -a v0.1-infra -m "Week 1 complete: ultra-lightweight stack + Hive/STU dual-provider LLM adapter"
```

---

## Week 1 Exit Checklist

- [ ] Lý thuyết (~2h): Đã nắm *Tokenization, Context Window, Temperature/Top-p, Structured Outputs, KV Cache & Prompt Caching*.
- [ ] `pytest` xanh 100% (compose guard + Hive/STU unit tests + FastAPI smoke & URI integration tests).
- [ ] `docker compose up -d` chỉ chạy core local services (≤15 phút), RAM thực đo đã ghi vào `docs/provider-notes.md`.
- [ ] External PostgreSQL & Redis ping xanh qua `GET /api/v1/infra/health`; cả `provider="hive"` (DeepSeek) và `provider="stu"` (Anthropic) trả về HTTP `200` qua `POST /api/v1/llm/smoke`.
- [ ] Đã gắn tag `v0.1-infra`.

---

*Made by Anh Tu - Share to be share*
