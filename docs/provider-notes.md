# Hồ Sơ Xác Minh Hạ Tầng & Nhà Cung Cấp LLM (Week 01)

Tài liệu này ghi nhận thông số kỹ thuật thực tế (không chứa giá trị bí mật), kiến trúc kết nối và các quy tắc vận hành cho hai cổng LLM (**Hive DeepSeek** & **STU Anthropic**) cùng các dịch vụ quản lý bên ngoài (**Supabase PostgreSQL**, **Upstash Redis**, **Langfuse Cloud**) trên nền mã nguồn `jamwithai/production-agentic-rag-course`.

---

## Tổng Quan Kiến Trúc Kết Nối

```mermaid
flowchart LR
    ENV[".env (Git-ignored)<br/>HIVE_*, STU_ANTHROPIC_*,<br/>POSTGRESQL_URI, REDIS_URL,<br/>LANGFUSE_BASE_URL"] --> APP

    subgraph LOCAL["Docker Compose Default (Local Mac)"]
        APP["FastAPI App<br/>(src/main.py + LLMClient)"]
        OS["OpenSearch 2.19"]
        APP --> OS
    end

    subgraph EXTERNAL["External & Managed Services (0 MB Local RAM)"]
        PG[("PostgreSQL<br/>(Supabase · 5432)")]
        RD[("Redis TLS<br/>(Upstash · rediss://6379)")]
        LF["Langfuse Cloud<br/>(jp.cloud.langfuse.com)"]
        HIVE["Hive Gateway<br/>(api.thehive.ai · OpenAI-compatible)"]
        STU["STU Platform<br/>(aiportalapi.stu-platform.live · Anthropic)"]
    end

    APP --> PG
    APP --> RD
    APP -.-> LF
    APP -->|"provider=hive (Default)"| HIVE
    APP -->|"provider=stu (Judge / Fallback)"| STU
```

---

## 1. Hive Gateway (DeepSeek Harness)

| Thuộc tính | Giá trị / Trạng thái xác minh | Ghi chú kỹ thuật |
|---|---|---|
| **Base URL (`HIVE_BASE_URL`)** | `https://api.thehive.ai/api/v3` | Giao thức chuẩn OpenAI-compatible (`/chat/completions`). |
| **Model mặc định (`HIVE_MODEL`)** | `deepseek-ai/deepseek-v4.1-flash` | Đọc động từ `.env`, không hardcode trong mã nguồn. |
| **Xác thực (`HIVE_API_KEY`)** | Đã cấu hình trong `.env` | Truyền qua `api_key` (Bearer token) của `openai` Python SDK. |
| **Tool Calling** | Cần xác minh khi chạy live smoke test ở Task 4 | Adapter `HiveOpenAIAdapter` (Task 3) truyền danh sách `tools` theo chuẩn OpenAI `function` schema. |
| **Reasoning (`reasoning_content`)** | Cần xác minh khi chạy live smoke test ở Task 4 | Khi bật `thinking=True` (`LLM_THINKING=on`), adapter **không gửi** `temperature` để tránh xung đột với reasoning mode và **giữ nguyên** `reasoning_content` trong `build_assistant_message()` cho các vòng lặp multi-turn tool calling. |
| **Bảng giá & Quota thực tế** | Cần xác minh khi chạy live smoke test ở Task 4 | Đối chiếu mức tiêu thụ token thực tế trên response `usage` khi chạy smoke test. |

---

## 2. STU Platform (Anthropic Claude)

| Thuộc tính | Giá trị / Trạng thái xác minh | Ghi chú kỹ thuật |
|---|---|---|
| **Base URL (`STU_ANTHROPIC_BASE_URL`)** | `https://aiportalapi.stu-platform.live/jpe` | Cổng Anthropic Messages API (`/v1/messages`). |
| **Cơ chế xác thực** | Cả `STU_ANTHROPIC_API_KEY` và `STU_ANTHROPIC_AUTH_TOKEN` đều đã cấu hình | `anthropic` SDK hỗ trợ `api_key` (`x-api-key`) và `auth_token` (`Authorization: Bearer`). Cần xác minh cơ chế cổng STU chấp nhận khi chạy live smoke test ở Task 4. |
| **Model mặc định (`STU_ANTHROPIC_MODEL`)** | `Claude-Haiku-4.5` | Phù hợp cho smoke test và các tác vụ cần độ trễ thấp. |
| **Phân tầng Alias trong `.env`** | - `OPUS`: `Claude-Sonnet-4.5`<br>- `SONNET`: `Claude-Sonnet-4.5`<br>- `HAIKU`: `Claude-Sonnet-4.5`<br>- `SUBAGENT`: `Claude-Sonnet-4.5` | Các biến `STU_ANTHROPIC_DEFAULT_*_MODEL` và `STU_CLAUDE_CODE_SUBAGENT_MODEL` hiện ánh xạ về `Claude-Sonnet-4.5`. |
| **Chuẩn hóa Message** | Tách `system` prompt | Anthropic Messages API tách message có `role="system"` ra tham số `system` riêng biệt khỏi mảng `messages` (triển khai ở `StuAnthropicAdapter`, Task 3). |
| **Chiến lược Phase 2 (`JUDGE_MODEL`)** | Dự kiến dùng Claude trên STU | Tách họ model giữa **Generator** (DeepSeek trên Hive) và **Judge** (Claude trên STU) để triệt tiêu **Self-Preference Bias** (thiên vị khi cùng một model vừa sinh vừa chấm) trong hệ thống đánh giá RAG/Agent. |
| **Bảng giá & Rate Limit** | Cần xác minh khi chạy live smoke test ở Task 4 | Ghi nhận thêm từ phản hồi thực tế ở Task 4. |

---

## 3. External & Managed Services (Thay Thế Container Nặng)

Trong `compose.yml` gốc của `jamwithai`, các dịch vụ lưu trữ và quan sát (đặc biệt là cụm **Langfuse v3** gồm `langfuse-web`, `langfuse-worker`, `clickhouse`, `langfuse-postgres`, `langfuse-redis`, `langfuse-minio` cùng `postgres`, `redis`, `ollama`) tiêu tốn lượng lớn RAM trên máy cá nhân. Việc chuyển sang các dịch vụ bên ngoài đã cấu hình trong `.env` giúp đưa các container trên vào `profiles` tùy chọn ở Task 2:

1. **PostgreSQL (`POSTGRESQL_URI`):**
   - **Thông số quan sát:** Scheme `postgresql://`, cổng `5432`, có thông tin xác thực, endpoint cloud (`*.supabase.co`), hiện chưa có query parameter `sslmode` tường minh trong URI.
   - **Xử lý kỹ thuật:** Hàm `normalize_postgres_uri()` chuẩn hóa tiền tố `postgres://` → `postgresql://` cho SQLAlchemy 2.x, còn `check_postgres_health()` che toàn bộ credentials và chỉ trả về trạng thái `"ok" | "error"`.
   - **Xác minh thực tế:** Trạng thái SSL/TLS mặc định với Supabase và kết nối `SELECT 1` qua `GET /api/v1/infra/health` **cần xác minh khi chạy live smoke test ở Task 4**.

2. **Redis (`REDIS_URL`):**
   - **Thông số quan sát:** Scheme `rediss://` (bật TLS), cổng `6379`, có thông tin xác thực, endpoint cloud (`*.upstash.io`).
   - **Xử lý kỹ thuật:** Sử dụng trực tiếp `redis` Python client hỗ trợ TLS qua URI `rediss://`.
   - **Xác minh thực tế:** Lệnh `PING` qua `GET /api/v1/infra/health` **cần xác minh khi chạy live smoke test ở Task 4**.

3. **Langfuse Cloud (`LANGFUSE_BASE_URL`):**
   - **Thông số quan sát:** `https://jp.cloud.langfuse.com` (Langfuse Cloud vùng JP); cả `LANGFUSE_PUBLIC_KEY` và `LANGFUSE_SECRET_KEY` đều đã cấu hình.
   - **Định mức Free Tier:** Hobby Plan (mức tham chiếu 50k units/tháng theo kế hoạch master plan; quota thực tế trên workspace hiện tại cần đối chiếu trên dashboard Langfuse Cloud).
   - **Xử lý kỹ thuật:** Hàm `get_langfuse_host()` ưu tiên `LANGFUSE_BASE_URL` và fallback về `LANGFUSE_HOST` nếu có.

---

## 4. Quy Tắc Data Residency & Bảo Mật Secret

- **Phân vùng dữ liệu (Data Residency):**
  - Cổng **Hive / DeepSeek** chỉ được phép sử dụng với **dữ liệu public, mock hoặc demo** (ví dụ: bài báo khoa học arXiv công khai, dữ liệu tổng hợp phục vụ giảng dạy/lab).
  - **Tuyệt đối không** gửi mã nguồn nội bộ doanh nghiệp, dữ liệu khách hàng, tài liệu dính NDA, PII (Personally Identifiable Information) hoặc thông tin định danh nhạy cảm lên API bên thứ ba.
- **Bảo mật Secret & Trace:**
  - File `.env` đã được khai báo trong `.gitignore` (dòng 102) và không được Git theo dõi.
  - Không commit secret, không in giá trị `HIVE_API_KEY`, `STU_ANTHROPIC_API_KEY`, `STU_ANTHROPIC_AUTH_TOKEN`, `POSTGRESQL_URI`, `REDIS_URL`, `LANGFUSE_SECRET_KEY` ra log, stdout hay HTTP response.
  - Các lỗi upstream phải đi qua cơ chế redaction trong `LLMProviderError` (Task 3) trước khi trả về tầng FastAPI (Task 4).

---

## Local RAM Baseline (docker stats)

> **Trạng thái:** Đã đo thực tế ngày **2026-12-20** sau khi chạy `docker compose up --build -d` (thời gian build & start lần đầu: `6m 25s`, đạt chuẩn `≤15 phút`). Cả 2 container đều đạt trạng thái `healthy`.

Lệnh thu thập:

```bash
docker compose up --build -d
docker compose ps
docker stats --no-stream rag-opensearch rag-api
```

| Container Name | Image | Mem Usage / Limit | Mem % | CPU % | Ghi chú |
|---|---|---|---|---|---|
| `rag-opensearch` | `opensearchproject/opensearch:2.19.0` | `1.155 GiB / 7.655 GiB` | `15.09%` | `2.23%` | Hybrid Search engine (`healthy` sau ~10.8s) |
| `rag-api` | `adlcmind-api` (`uvicorn --workers 4`) | `1.683 GiB / 7.655 GiB` | `21.99%` | `1.72%` | FastAPI app nối external Supabase + Redis + Langfuse Cloud (`healthy`) |

**Tổng RAM Local Baseline:** **~2.84 GiB** (đạt đúng mục tiêu siêu nhẹ ~2–3 GB RAM; `ollama`, `postgres`, `redis`, `langfuse*`, `clickhouse`, `airflow`, `opensearch-dashboards` đều nằm sau optional `profiles`, tốn **0 MB RAM** khi chạy mặc định).

**Kết quả Live Smoke Verification qua Docker (`http://localhost:8000`):**
- `GET /api/v1/infra/health` $\rightarrow$ `{"postgres":"ok","redis":"ok","langfuse_host_configured":true}`
- `POST /api/v1/llm/smoke` (`provider="hive"`) $\rightarrow$ HTTP `200`, `deepseek-ai/deepseek-v4.1-flash-1214`, `content: "HIVE_OK"` (`50` tokens)
- `POST /api/v1/llm/smoke` (`provider="stu"`) $\rightarrow$ HTTP `200`, `Claude-Haiku-4.5`, `content: "STU_OK"` (`22` tokens)

---

*Made by Anh Tu - Share to be share*

