# ADLC Mind (AI Engineer 2027) — Master Implementation Plan (v2)

> **Phương pháp lập kế hoạch:** Áp dụng cấu trúc `writing-plans` (bite-sized tasks, interfaces rõ ràng, Exit Gate định lượng, Review Focus) và đã tích hợp toàn bộ phản biện từ phiên review độc lập. Các bước dùng checkbox (`- [ ]`) để theo dõi tiến độ hằng tuần.

**Goal:** Chuyển dịch từ Software Engineer sang **AI Engineer, Giảng viên CNTT & Tư vấn (Consultant) về AI Engineering & Enterprise ADLC** trong năm 2027, sở hữu đủ hệ thống chạy thật, benchmark so sánh với công cụ thương mại, 3 bộ Lab giảng dạy, 3 Case Study thực đo và 1 bộ Consulting Kit sẵn sàng triển khai cho doanh nghiệp.

**Architecture:** Tiến triển theo **Phương án A (16 tuần · 128–176 giờ, vừa khít ngân sách 8–12h/tuần có tuần đệm)**: (1) Nén Phase 1 còn 5 tuần theo chế độ *study & adapt* dự án chuẩn `jamwithai/production-agentic-rag-course` qua lớp LLM provider-agnostic; (2) Phase 2 (3 tuần) bổ sung Systematic Evals, MCP, Data Governance/AI Security và Mini Coding Agent trong Docker Sandbox + Tuần 9 đệm; (3) Phase 3 (5 tuần) xây Enterprise ADLC Blueprint không phụ thuộc công cụ (*tool-agnostic*: `AGENTS.md`, Spec template, Worktree-in-Container Harness, CI/CD Verification); (4) Phase 4 (2 tuần) benchmark đối chiếu với công cụ thương mại, hoàn thiện Consulting Kit và chạy Pilot Workshop.

**Tech Stack:** Python 3.12+, Docker Compose, FastAPI, PostgreSQL 16, OpenSearch 2.19, Apache Airflow 3.0, Docling, Jina Embeddings (tùy chọn `bge-m3` cho tiếng Việt/on-prem), Langfuse, Redis, LangGraph, FastMCP (`modelcontextprotocol/python-sdk`), `vibrantlabsai/ragas`, LiteLLM / OpenAI-compatible provider config, Git Worktree + Docker Sandbox, GitHub Actions.

**Inputs & Spec Basis:** Kết quả phỏng vấn `/grill-me` (mục tiêu Giảng dạy + Tư vấn, 8–12h/tuần, Hybrid ADLC, Docker + ngân sách API thấp với DeepSeek harness) + Báo cáo Review độc lập (xử lý toàn bộ lỗi Critical/High).

---

## Global Constraints

- **Quỹ thời gian cứng:** 8–12 giờ/tuần × 16 tuần = **128–192 giờ** (tổng ước lượng kế hoạch này: **128–176 giờ**, đã tính tuần đệm).
- **Cơ cấu Just-in-Time Theory:** Mỗi tuần học (trừ Tuần 9 đệm) chia đều **~2 giờ Lý thuyết + 6–10 giờ Thực hành** — học đúng nguyên lý nền ngay trước khi code phần đó, không dàn trải Deep Learning/PyTorch trước.
- **Không hardcode model ID:** Mọi tên model và chế độ suy luận nằm trong biến môi trường (`LLM_BASE_URL`, `LLM_MODEL`, `LLM_THINKING=on|off`, `JUDGE_MODEL`). Bắt buộc kiểm tra model ID & bảng giá hiện hành tại `https://api-docs.deepseek.com/quick_start/pricing` ở Tuần 1 (tránh tên model cũ đã retire).
- **Data Residency & NDA tuyệt đối:** DeepSeek API (lưu dữ liệu tại PRC) **chỉ dùng cho dữ liệu public/mock/demo**. Tuyệt đối **không** đưa source code công ty cũ, khách hàng, hay dữ liệu dính NDA lên DeepSeek API. Mọi benchmark Phase 3 chỉ chạy trên repo OSS hoặc repo cá nhân tự sở hữu.
- **Tách lớp cô lập bảo mật:** Git Worktree chỉ cô lập filesystem; mọi lệnh `run_command` của agent bắt buộc chạy trong **Docker container** (`--network none` khi runtime, mount worktree vào container).
- **Case Study tối thiểu (MV Case Study):** Để tránh nghẽn chuyển Phase, định nghĩa *Minimum Viable Case Study* = **≥1.500 từ + sơ đồ kiến trúc + bảng số liệu thực đo + repo tag**; bản mở rộng chi tiết có thể trau chuốt thêm ở tuần đệm.
- **Định danh & Bản quyền:** Mọi tài liệu/lab/case study xuất bản theo tư duy Anh Tú đều gắn footer `Made by Anh Tu - Share to be share`.

---

## Review Focus (5 Failure Modes Dễ Gãy Nhất — Đều Có Kiểm Chứng Riêng)

1. **Quá tải giờ dẫn đến bỏ dở dây chuyền:** Bị khóa ở Phase 1–2 do ôm quá nhiều việc hoặc viết lại từ đầu → *Kiểm chứng tại Task 1, Task 5, Task 9 (tuần đệm bắt buộc).*
2. **Rủi ro Data Residency / Lộ PII & Secrets vào LLM/Trace:** Gửi dữ liệu nhạy cảm lên API nước ngoài hoặc để PII lọt vào log Langfuse → *Kiểm chứng tại Task 7 (ma trận dữ liệu + test PII redaction).*
3. **Prompt Injection qua GitHub Issue / PR & `pull_request_target`:** Kẻ tấn công chèn chỉ dẫn độc hại vào Issue/PR hoặc mở PR từ fork để đánh cắp secret trong Actions → *Kiểm chứng tại Task 11 (≥5 injection payload, chặn PR từ fork, token least-privilege).*
4. **LLM-as-a-Judge thiên vị chính mình (Self-Preference Bias) & Benchmark nhiễu:** Dùng cùng 1 model vừa sinh vừa chấm, hoặc chỉ chạy 1 lần trên 10 task → *Kiểm chứng tại Task 6 (calibrate với ≥20 nhãn người, agreement ≥80%) và Task 13 (≥15 task × 3 runs có `FAIL_TO_PASS` test + đối chiếu công cụ thương mại).*
5. **Agent thoát Sandbox hoặc hỏng vòng lặp Tool Calling với Thinking Mode:** Chạy `run_command` trên máy host hoặc xử lý sai `reasoning_content` giữa các lượt tool call → *Kiểm chứng tại Task 8 và Task 10 (0 lần truy cập mạng/FS ngoài mount + unit test multi-turn tool loop).*

---

## Kiến Trúc Tiến Triển 16 Tuần

```mermaid
flowchart TD
    P1["PHASE 1 (Tuần 1 - 5 · 40-54h)<br/>Production Agentic RAG<br/>(Study & Adapt jamwithai + Early Eval)"] --> G1{"Exit Gate 1<br/>(Định lượng)"}
    G1 --> P2["PHASE 2 (Tuần 6 - 8 · 24-36h)<br/>Evals + MCP & Data Governance +<br/>Mini Coding Agent Sandbox"]
    P2 --> G2{"Exit Gate 2<br/>(Định lượng)"}
    G2 --> BUF["Tuần 9 (6-10h)<br/>BUFFER & Chuẩn Bị Repo OSS"]
    BUF --> P3["PHASE 3 (Tuần 10 - 14 · 40-52h)<br/>Tool-Agnostic Enterprise ADLC<br/>(Worktree-in-Container -> Vertical Slice -> Multi-Agent)"]
    P3 --> P4["PHASE 4 (Tuần 15 - 16 · 18-24h)<br/>Benchmark vs Tool Thương Mại +<br/>Consulting Kit + Pilot Workshop"]
    P4 --> G3{"Exit Gate 3<br/>(Sẵn Sàng Tư Vấn 2027)"}
```

---

## Phase 1 (Tuần 1 – 5 · 40–54h): Production Agentic RAG Foundation

*Chế độ thực hiện: **Study & Adapt** dự án chuẩn `jamwithai/production-agentic-rag-course` (đọc → chạy → thay adapter & đo đạc, KHÔNG viết lại từ đầu các phần boilerplate).*

### Task 1 (Tuần 1 · 8–10h): Hạ Tầng Docker Nhẹ & Provider-Agnostic LLM Adapter

**Theory (~2h):** *LLM Inference Fundamentals* — Tokenization, Context Window, Temperature/Top-p, Structured Outputs, KV Cache & Prompt Caching (vì sao cache giảm mạnh TTFT & chi phí). Tài liệu: provider API docs & hướng dẫn Prompt Caching.

**Artifacts / Files:**
- Fork: `jamwithai/production-agentic-rag-course` (nhánh `main`)
- Create: `src/llm/provider.py` (adapter OpenAI-compatible / LiteLLM)
- Modify: `docker-compose.yml`, `.env.example`

**Interfaces:**
- Consumes: Repo gốc `jamwithai/production-agentic-rag-course`
- Produces: `LLMClient.complete(messages, thinking: bool, tools: list | None)` đọc từ `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`, `LLM_THINKING`

**Review Gate:** `yes (Foundation — kiểm tra RAM thực tế & model ID hiện hành)`

- [ ] **Step 1:** Xác minh model ID, hỗ trợ tool calling, cách xử lý `reasoning_content` và bảng giá hiện hành tại `https://api-docs.deepseek.com/quick_start/pricing`. Ghi kết quả vào `docs/provider-notes.md`.
- [ ] **Step 2:** Kiểm tra phiên bản Langfuse trong repo (v2 hay v3 — lưu ý v3 có ClickHouse/MinIO ăn RAM) và tắt service Ollama khỏi `docker-compose.yml` mặc định để giảm tải RAM máy host.
- [ ] **Step 3:** Implement `src/llm/provider.py` dùng cấu hình provider-agnostic (hỗ trợ chuyển đổi giữa DeepSeek / OpenRouter / Gemini / Ollama chỉ bằng `.env`, không hardcode tên model).
- [ ] **Step 4:** Chạy `docker compose up -d` và đo RAM thực tế (`docker stats --no-stream`) + smoke test 1 request qua FastAPI.
  - *Expected:* Toàn bộ services healthcheck xanh trong ≤15 phút từ clean clone; FastAPI trả về phản hồi hợp lệ từ provider đã cấu hình.
- [ ] **Step 5:** Commit & tag `v0.1-infra`.

---

### Task 2 (Tuần 2 · 8–10h): Data Ingestion Pipeline (arXiv + Docling + Airflow)

**Theory (~2h):** *Document Parsing Theory* — OCR vs Layout-aware parsing (vì sao mất cấu trúc bảng, tiêu đề, thứ tự đọc làm gãy RAG ngay từ đầu vào). Tài liệu: kiến trúc Docling & blog kỹ thuật PDF parsing cho RAG.

**Artifacts / Files:**
- Adapt: module `arxiv` client, parser `Docling`, Airflow DAG có sẵn của repo
- Output: Bảng dữ liệu ≥50 bài báo trong PostgreSQL 16 + log thống kê lỗi

**Interfaces:**
- Consumes: Stack Docker Compose từ Task 1
- Produces: Corpus ≥50 bài báo đã parse cấu trúc section trong PostgreSQL

- [ ] **Step 1:** Đọc code `arxiv` client và Airflow DAG mẫu của repo (chỉ chỉnh tham số giới hạn số bài báo và cấu hình retry/rate-limit, không viết lại từ đầu).
- [ ] **Step 2:** Chạy DAG nạp thử 10 bài báo để đo tốc độ `Docling` trên CPU và tải model lần đầu, sau đó chạy nạp **≥50 bài báo**.
- [ ] **Step 3:** Kiểm tra tỷ lệ thành công trong PostgreSQL và log Airflow.
  - *Expected:* ≥50 bài báo được lưu đầy đủ metadata + section text; tỷ lệ lỗi parse <5%; **không** commit/redistribute file PDF gốc vào Git (tuân thủ bản quyền arXiv).
- [ ] **Step 4:** Ghi lại trade-off tốc độ CPU vs chất lượng giữ bố cục của Docling vào ghi chú Case Study #1. Commit & tag `v0.2-ingest`.

---

### Task 3 (Tuần 3 · 8–12h): OpenSearch BM25 + Hybrid Search (RRF) & Bảng So Sánh 20 Truy Vấn

**Theory (~2h):** *Information Retrieval (IR) Core* — Bản chất **BM25** vs **Dense Embeddings & Cosine Similarity**, chiến lược Chunking, công thức **RRF** ($1 / (k + \text{rank})$) và metrics **Recall@K, Precision@K, MRR, NDCG**. Tài liệu: OpenSearch hybrid search docs & bài gốc RRF.

**Artifacts / Files:**
- Adapt: OpenSearch index mapping, section-aware chunking, Jina embeddings pipeline, RRF search endpoint
- Create: `evals/phase1_retrieval_20.json` (20 câu hỏi mẫu kèm bài báo/đoạn đúng) + `scripts/compare_retrieval.py`

**Interfaces:**
- Consumes: Corpus ≥50 bài báo từ Task 2
- Produces: API tìm kiếm hỗ trợ chế độ `mode=bm25|vector|hybrid` + bảng điểm Recall@5 / MRR

- [ ] **Step 1:** Cấu hình OpenSearch 2.19 (xác minh native RRF `score-ranker-processor` hoạt động trên bản đang chạy), nạp index BM25 và test lọc metadata/field boosting.
- [ ] **Step 2:** Chạy section-aware chunking + tạo embeddings qua Jina API (dùng quota miễn phí ~10M token; ghi chú thêm option local `bge-m3` / `multilingual-e5` cho bài toán tiếng Việt hoặc on-prem vì weights Jina v3 là CC-BY-NC).
- [ ] **Step 3:** Tự tạo **20 truy vấn mẫu** (gồm truy vấn từ khóa chính xác, truy vấn ngữ nghĩa mơ hồ và truy vấn thuật ngữ chuyên sâu) và gán nhãn bài báo/chunk đúng.
- [ ] **Step 4:** Chạy `scripts/compare_retrieval.py` xuất bảng so sánh **BM25 vs Vector vs Hybrid RRF** (Recall@5, MRR).
  - *Expected:* Có bảng số liệu định lượng rõ ràng, chỉ ra được cụ thể trường hợp nào BM25 thắng và trường hợp nào Hybrid RRF thắng.
- [ ] **Step 5:** Commit & tag `v0.3-hybrid-search`.

---

### Task 4 (Tuần 4 · 8–10h): Core RAG Streaming + Langfuse + Redis Cache + Khởi Tạo Early Eval

**Theory (~2h):** *LLM Systems Performance* — TTFT (Time to First Token), TPOT, phân phối p50/p95/p99 latency, Exact Caching vs Semantic Caching. Tài liệu: Langfuse tracing concepts & tài liệu LLM latency optimization.

**Artifacts / Files:**
- Adapt: FastAPI SSE streaming endpoint, Gradio UI, Langfuse instrumentation, Redis cache layer
- Create: `scripts/bench_latency_cost.py`

**Interfaces:**
- Consumes: Hybrid search API từ Task 3 + `LLMClient` từ Task 1
- Produces: End-to-end RAG API có trích dẫn, trace Langfuse, Redis cache và số liệu p50/p95 + chi phí

- [ ] **Step 1:** Nối tầng retrieval với `LLMClient` (yêu cầu trả về inline citations), bật SSE streaming qua FastAPI và kiểm tra trên Gradio UI.
- [ ] **Step 2:** Tích hợp Langfuse tracing cho toàn bộ chuỗi *(retrieve → rerank/RRF → prompt → generation)* và bật Redis cache cho truy vấn lặp lại.
- [ ] **Step 3:** Chạy `scripts/bench_latency_cost.py` trên 20 câu hỏi ở Task 3 (lượt 1: cold cache; lượt 2: warm cache).
  - *Expected:* Ghi nhận được `p50`, `p95` latency; **warm cache giảm latency ≥50%**; tính được chi phí thực tế **\$/1.000 queries** từ trace Langfuse.
- [ ] **Step 4:** Commit & tag `v0.4-rag-ops`.

---

### Task 5 (Tuần 5 · 8–12h): LangGraph Agentic Loop + Lab Package #1 + MV Case Study #1

**Theory (~2h):** *Workflow vs Agent* — Finite State Machine / Graph control flow; khi nào dùng deterministic workflow vs autonomous agent. Tài liệu: *Building Effective Agents* (Anthropic) & LangGraph conceptual guide.

**Artifacts / Files:**
- Adapt: LangGraph workflow (guardrail → retrieve → grade → rewrite); *Telegram Bot để chế độ Optional*
- Create: `labs/lab-01-production-rag/` (`README.md`, `rubric.md`, nhánh/tag `lab01-starter` & `lab01-solution`)
- Create: `docs/case-studies/01-production-agentic-rag.md`

**Interfaces:**
- Consumes: RAG Pipeline & số liệu đo đạc từ Task 3–4
- Produces: **Lab Package #1** (dạy được cho sinh viên/dev) + **Minimum Viable Case Study #1**

**Review Gate:** `yes (Exit Gate 1 — phải qua mới sang Phase 2)`

- [ ] **Step 1:** Hoàn thiện đồ thị LangGraph và test đủ 3 kịch bản: câu hỏi hợp lệ, câu hỏi ngoài miền (out-of-domain guardrail), câu hỏi phải viết lại (query rewrite). *(Bỏ qua Telegram Bot nếu sát giờ 10h/tuần.)*
- [ ] **Step 2:** Đóng gói **Lab Package #1**: viết `README.md` (Learning Outcomes, hướng dẫn setup, 3 bài tập mở rộng), `rubric.md` (thang điểm 100), tạo tag `lab01-starter` và `lab01-solution`.
- [ ] **Step 3:** Viết và xuất bản **MV Case Study #1** (≥1.500 từ): sơ đồ Mermaid kiến trúc, bảng BM25 vs Vector vs RRF, số liệu p50/p95 & \$/1.000 queries, trade-off hạ tầng và attribution MIT cho `jamwithai`.
- [ ] **Step 4:** **Kiểm tra Exit Gate 1:**
  - Clean clone → `docker compose up -d` xanh toàn bộ trong ≤15 phút.
  - ≥50 bài báo nạp thành công, tỷ lệ lỗi <5%.
  - Có bảng Recall@5/MRR trên ≥20 câu; có p50/p95, cache giảm latency ≥50%, có \$/1.000 queries.
  - Lab Package #1 + MV Case Study #1 (≥1.500 từ) đã publish & gắn tag `v1.0-phase1-done`.

---

## Phase 2 (Tuần 6 – 8 · 24–36h): Cầu Nối AI Engineer 2027

### Task 6 (Tuần 6 · 8–12h): Systematic Evals & Judge Calibration

**Theory (~2h):** *Evaluation Theory* — Retrieval vs Generation metrics (Faithfulness, Context Recall), *LLM-as-a-Judge* cùng 3 thiên kiến kinh điển (*self-preference, position, verbosity bias*), đo đồng thuận người–máy (Cohen's Kappa / agreement). Tài liệu: Ragas metrics docs & Langfuse Evaluation guide.

**Artifacts / Files:**
- Create: `evals/golden_dataset.jsonl` (30–50 mẫu, mở rộng từ 20 câu ở Task 3)
- Create: `evals/human_calibration_20.jsonl` (20 mẫu anh tự chấm tay để hiệu chuẩn judge)
- Create: `evals/run_eval.py` (tích hợp `vibrantlabsai/ragas` + Langfuse Datasets)

**Interfaces:**
- Consumes: RAG API & 20 câu hỏi từ Phase 1
- Produces: `python evals/run_eval.py --tag <run_name>` trả về JSON điểm Recall@5, MRR, Faithfulness, Relevance + đẩy lên Langfuse

- [ ] **Step 1:** Mở rộng tập dữ liệu chuẩn lên **30–50 câu hỏi** kèm gold passage và câu trả lời tham chiếu.
- [ ] **Step 2:** Chấm tay **20 mẫu** (đạt / không đạt về Faithfulness & Relevance) để làm bộ chuẩn hiệu chuẩn (calibration set).
- [ ] **Step 3:** Viết `evals/run_eval.py` dùng `ragas` + Langfuse Datasets. Để giảm *self-preference bias*, ưu tiên cấu hình `JUDGE_MODEL` khác với model sinh câu trả lời (hoặc dùng rubric chấm điểm nhị phân chặt chẽ).
- [ ] **Step 4:** Chạy calibration check trên 20 mẫu chấm tay và tinh chỉnh prompt judge cho đến khi **độ đồng thuận Judge–Human ≥80%**.
- [ ] **Step 5:** Chạy full `evals/run_eval.py` và kiểm tra tổng thời gian chạy **≤10 phút**. Commit & tag `v2.0-evals`.

---

### Task 7 (Tuần 7 · 8–12h): MCP Server + Data Governance & AI Security Module

**Theory (~2h):** *Protocol & AI Security* — Kiến trúc **MCP** (Host–Client–Server, Tools vs Resources vs Prompts); **OWASP Top 10 for LLM Applications** (Direct vs Indirect Prompt Injection, Sensitive Info Disclosure, Excessive Agency); Data Residency & Governance. Tài liệu: MCP specification & OWASP LLM Top 10.

**Artifacts / Files:**
- Create: `mcp_server/rag_mcp.py` (dùng `modelcontextprotocol/python-sdk` FastMCP)
- Create: `data/mock_enterprise_vn/` (10–20 tài liệu nội bộ tiếng Việt giả lập có gắn `role`: `public`, `engineering`, `hr` và PII giả như SĐT, CCCD, email)
- Create: `src/security/pii_guard.py`, `tests/security/test_prompt_injection.py`
- Create: `docs/governance/enterprise-data-governance.md`

**Interfaces:**
- Consumes: Hybrid Search API từ Phase 1
- Produces: MCP Server chạy trên ≥2 AI client + bộ test bảo mật + Ma trận Data Governance

- [ ] **Step 1:** Bọc API RAG thành **MCP Server** (`search_knowledge`, `get_document_chunk`) bằng FastMCP; kiểm thử gọi được từ **≥2 client** (ví dụ: Antigravity / Claude Code / MCP Inspector).
- [ ] **Step 2:** Nạp mini-corpus **10–20 tài liệu tiếng Việt giả lập** vào một index riêng trên OpenSearch (không làm RBAC giả trên arXiv public) và triển khai lọc quyền theo `role` ngay trong OpenSearch query filter.
- [ ] **Step 3:** Cài lớp **PII Redaction** (mask email, SĐT, CCCD/token trước khi gửi lên LLM API và trước khi ghi trace vào Langfuse) + bộ test `test_prompt_injection.py` gồm **≥5 payload** (override system prompt, trích xuất tài liệu trái role, rò rỉ system prompt).
  - *Expected:* Chặn được **≥4/5 payload**; 0 chuỗi PII lọt vào payload gửi LLM hoặc log Langfuse.
- [ ] **Step 4:** Viết `docs/governance/enterprise-data-governance.md`: Ma trận **Phân loại dữ liệu → Chọn Provider** (DeepSeek API = chỉ Public/Demo; Open-weights self-host / US-EU hosted / AWS Bedrock / Azure OpenAI / Vertex AI = dữ liệu nội bộ doanh nghiệp) + ghi chú tham chiếu Nghị định 13/2023 & Luật BVDLCN Việt Nam (*cần kiểm chứng điều khoản cụ thể với luật sư/compliance khi tư vấn thật*). Commit & tag `v2.1-mcp-security`.

---

### Task 8 (Tuần 8 · 8–12h): Mini Coding Agent (First Principles) + Docker Sandbox + Lab #2 & Case Study #2

**Theory (~2h):** *Coding Agent First Principles* — Vòng lặp **ReAct**, cơ chế Tool/Function Calling, **Context Engineering** (*Context Rot*, *Lost-in-the-Middle*, *Compaction*), và mô hình cô lập Sandbox (FS vs Process vs Network). Tài liệu: bài viết Context Engineering của Anthropic & README `SWE-agent/mini-swe-agent`.

**Artifacts / Files:**
- Create: `mini_agent/agent.py` (~300–400 dòng Python, tham chiếu `SWE-agent/mini-swe-agent`)
- Create: `mini_agent/Dockerfile.sandbox` (bake sẵn Python/pytest/ripgrep lúc build)
- Create: `tests/mini_agent/test_tool_loop.py`, `tests/mini_agent/test_sandbox_isolation.py`
- Create: `labs/lab-02-mini-coding-agent/` + `docs/case-studies/02-under-the-hood-coding-agent.md`

**Interfaces:**
- Consumes: `LLMClient` từ Task 1
- Produces: Mini Coding Agent chạy an toàn trong container cô lập + **Lab Package #2** + **MV Case Study #2**

**Review Gate:** `yes (Exit Gate 2 — kiểm tra rò rỉ sandbox & chất lượng tool loop)`

- [ ] **Step 1:** Xây dựng `Dockerfile.sandbox` cài sẵn toàn bộ dependency cần thiết lúc `docker build` (để khi runtime bật `--network none` vẫn chạy test bình thường).
- [ ] **Step 2:** Tự code `mini_agent/agent.py` (không dùng framework nặng) gồm đúng 4 tool: `read_file`, `edit_file`, `search_code` (`ripgrep`), `run_command` (luôn thực thi qua `docker exec` trong sandbox container, có `max_steps` và `timeout`). Xử lý đúng `reasoning_content` khi chạy multi-turn tool calls với thinking mode (viết unit test riêng cho gotcha này trong `test_tool_loop.py`).
- [ ] **Step 3:** Tạo **10 toy coding tasks** nhỏ (có sẵn pytest fail) và chạy kiểm thử `test_sandbox_isolation.py`.
  - *Expected:* Mini Agent giải được **≥6/10 toy tasks**; **0 lần** truy cập được mạng ra ngoài hoặc đọc/ghi file ngoài thư mục mount.
- [ ] **Step 4:** Đóng gói **Lab Package #2** + viết & xuất bản **MV Case Study #2** (≥1.500 từ: giải phẫu tool loop, gotcha `reasoning_content`, kiến trúc Docker Sandbox).
- [ ] **Step 5:** **Kiểm tra Exit Gate 2:** `run_eval.py` ≤10m; Judge–Human agreement ≥80%; MCP chạy trên ≥2 client; chặn ≥4/5 injection payloads; Mini Agent đạt ≥6/10 toy tasks với 0 thoát sandbox; Lab #2 & MV Case Study #2 đã publish. Tag `v2.2-phase2-done`.

---

## Tuần 9 (6–10h): BUFFER WEEK & Chuẩn Bị Target Repo Cho Phase 3

### Task 9 (Tuần 9 · 6–10h): Dọn Dẹp Nợ Kỹ Thuật & Chọn Target Repo Sạch

- [ ] **Step 1:** Hoàn thiện các đầu việc còn dang dở (nếu có) từ Phase 1–2; nâng cấp Case Study #1 hoặc #2 nếu cần.
- [ ] **Step 2:** Chọn **1–2 repo OSS hoặc repo cá nhân tự sở hữu 100%** (tuyệt đối không có code dính NDA) làm môi trường thử nghiệm cho Phase 3, đảm bảo repo chạy được unit test + linter trong Docker.
- [ ] **Step 3:** Chuẩn bị trước danh sách sơ bộ **15 task thật** (bug fix / feature nhỏ) kèm kịch bản tái lập lỗi (`FAIL_TO_PASS` test) để sang Phase 3 & Phase 4 dùng ngay.

---

## Phase 3 (Tuần 10 – 14 · 40–52h): Tool-Agnostic Enterprise ADLC Blueprint

### Task 10 (Tuần 10–11 · 16–20h): Worktree-in-Container Verification Harness & Code Context

**Theory (~3–4h / 2 tuần):** *Program Analysis & Verification* — AST (Abstract Syntax Tree) & Repo Map (tại sao *Agentic Search + AST* vượt trội Vector RAG với source code); *Deterministic vs Probabilistic Verification*. Tài liệu: tài liệu `Repo Map` của `Aider-AI/aider` & kiến trúc runtime `OpenHands/OpenHands`.

**Artifacts / Files:**
- Create: `adlc_harness/worktree_runner.py` (tạo Git Worktree → mount vào Docker Sandbox → chạy agent & verification loop)
- Create: `adlc_harness/code_context.py` (tích hợp `ripgrep` + tái dùng cơ chế repo-map `grep-ast` của `Aider-AI/aider`, không viết lại Tree-sitter parser từ đầu)
- Integrate: Kết nối MCP Server (Task 7) để đọc tài liệu kiến trúc/ADR

**Interfaces:**
- Consumes: `mini_agent` & `Dockerfile.sandbox` từ Task 8 + `rag_mcp.py` từ Task 7
- Produces: `run_verified_task(repo_path, spec_file, max_iters=5) -> TaskReport` (diff, test logs, cost, status)

- [ ] **Step 1:** Thiết kế tách biệt 2 lớp cô lập: **Git Worktree** tạo nhánh riêng cho mỗi task (cô lập FS) và **mount worktree đó vào Docker Container** (`--network none`, non-root user) để chạy mọi `run_command` (cô lập process/network). Tham chiếu kiến trúc runtime của `OpenHands/OpenHands`.
- [ ] **Step 2:** Gắn vòng phản hồi xác định (**Deterministic Verification Loop**): sau mỗi lần agent sửa file → chạy `lint` + `typecheck` + `pytest` trong container → nạp `stderr` lại cho agent tự sửa (tối đa 5 vòng) → dừng an toàn nếu hết vòng hoặc vượt ngân sách token.
- [ ] **Step 3:** Tích hợp repo-map (`grep-ast` / `aider` pattern) cho source code và RAG MCP Server cho tài liệu ADR/Spec.
- [ ] **Step 4:** Chạy thử trên 3 task thật ở repo mục tiêu từ Task 9.
  - *Expected:* Không có lệnh nào chạy trên máy host; worktree tự dọn sạch sau khi chạy; 3/3 task xuất được `TaskReport` đầy đủ diff + log + cost. Commit & tag `v3.0-harness`.

---

### Task 11 (Tuần 12–13 · 16–20h): Tool-Agnostic ADLC Blueprint & Secure Vertical Slice (Issue → PR)

**Theory (~3–4h / 2 tuần):** *Spec-Driven Dev & CI Security* — Đặc tả có Acceptance Criteria kiểm thử được; mô hình *Untrusted Input Boundary* trong CI/CD (`pull_request` vs `pull_request_target`). Tài liệu: GitHub Spec Kit & tài liệu bảo mật GitHub Actions cho PR từ fork.

**Artifacts / Files:**
- Create: `blueprint/AGENTS.md`, `blueprint/CLAUDE.md`, `blueprint/specs/spec-template.md` (tham chiếu GitHub Spec Kit: Requirements → Design → Acceptance Criteria kiểm thử được)
- Create: `blueprint/.github/workflows/adlc-pr-reviewer.yml` (tái dùng pattern của `The-PR-Agent/pr-agent`)
- Create: `adlc_harness/issue_to_pr.py` + `tests/security/test_issue_injection.py`

**Interfaces:**
- Consumes: `run_verified_task` từ Task 10
- Produces: **Tool-Agnostic Enterprise ADLC Blueprint** (cắm được vào Claude Code, Cursor, Copilot, Codex hoặc harness tự viết) + luồng Issue → Spec → Verified PR

**Review Gate:** `yes (Security Review — chống prompt injection qua Issue & bảo vệ GitHub Actions)`

- [ ] **Step 1:** Xây dựng bộ file chuẩn không phụ thuộc công cụ (`AGENTS.md`, `CLAUDE.md`, `spec-template.md` có Acceptance Criteria dạng test được, file cấu hình MCP chuẩn, script CI gate).
- [ ] **Step 2:** Nối luồng **Issue → Spec (Human Gate 1 duyệt) → `run_verified_task` → Tạo Pull Request (Draft)** với quyền token tối thiểu (*least-privilege*, không cho push thẳng vào `main`).
- [ ] **Step 3:** Triển khai **Automated PR Reviewer** trên GitHub Actions (tái dùng `The-PR-Agent/pr-agent` hoặc script gọn): chỉ comment lỗi có bằng chứng từ diff/CI; **tắt hoàn toàn với PR từ fork** (tránh lỗi `pull_request_target` lộ secrets); coi nội dung Issue/PR là **untrusted input**.
- [ ] **Step 4:** Chạy `test_issue_injection.py` (≥5 payload chèn trong nội dung Issue/PR) và chạy thực tế luồng Issue → PR xanh CI **≥3 lần liên tiếp** trên repo thử nghiệm. Commit & tag `v3.1-vertical-slice`.

---

### Task 12 (Tuần 14 · 8–12h): Controlled 3-Role Multi-Agent & Manual Baseline cho ROI

**Theory (~2h):** *Multi-Agent Coordination & Cost Modeling* — Toán **Compounding Error** ($p^n$), tách context chống Confirmation Bias, và mô hình phân tích độ nhạy ROI. Tài liệu: hướng dẫn thiết kế Multi-Agent Orchestration & tài liệu token/cost modeling.

**Artifacts / Files:**
- Create: `adlc_harness/orchestrator.py` (3 vai trò: Planner → Implementer → Deterministic-first Verifier)
- Create: `docs/consulting/roi-calculator.md` (hoặc bảng tính)

**Interfaces:**
- Consumes: `adlc_harness` từ Task 10–11 + Langfuse tracing từ Task 4
- Produces: Multi-agent pipeline có trace chi phí từng PR + Công thức ROI có baseline thủ công

- [ ] **Step 1:** **Đo baseline thủ công trước:** tự tay giải **5 task mẫu** và ghi lại thời gian thực tế (*time-on-task* + thời gian review).
- [ ] **Step 2:** Tách tối đa **3 vai trò độc lập**:
  - *Planner* (thinking mode bật): đọc Issue + repo-map → viết plan & test cases.
  - *Implementer* (model nhanh/rẻ): code & sửa lỗi trong Worktree-in-Container.
  - *Verifier* (context sạch): ưu tiên kết quả **deterministic** (test/lint/typecheck), sau đó mới dùng LLM review diff (khác model với Implementer nếu ngân sách cho phép).
- [ ] **Step 3:** Gắn Langfuse ghi lại tổng token, thời gian và **\$/PR**. Xây dựng mô hình **ROI cho team 5–20 dev** có phân tích độ nhạy (**±30%**) và **tính đủ chi phí thời gian con người review PR**. Commit & tag `v3.2-multi-agent-roi`.

---

## Phase 4 (Tuần 15 – 16 · 18–24h): Comparative Benchmark, Consulting Kit & Pilot Workshop

### Task 13 (Tuần 15 · 10–12h): Benchmark Đối Chiếu Công Cụ Thương Mại & Consulting Kit

**Theory (~2h):** *Software Agent Benchmarks & Engineering Metrics* — Định nghĩa **Pass@k** trong SWE-bench, khung đo hiệu suất **DORA / SPACE**, và quản trị thay đổi (*change management / AI champions*). Tài liệu: bài báo/tài liệu `SWE-bench` & tài liệu DORA metrics.

**Artifacts / Files:**
- Create: `benchmarks/tasks_15/` (≥15 task có sẵn `FAIL_TO_PASS` test trên repo OSS/tự sở hữu; có thể kèm 5 task từ SWE-bench Lite/Verified để đối chiếu chuẩn ngành)
- Create: `benchmarks/results_summary.md`
- Create: `consulting-kit/` gồm 4 tài liệu chuẩn doanh nghiệp:
  1. `01-adlc-readiness-assessment.md` (~20 câu hỏi đánh giá độ sẵn sàng của team dev)
  2. `02-enterprise-ai-coding-policy.md` (chính sách dữ liệu, model được phép dùng, review bắt buộc)
  3. `03-pilot-plan-30-60-90.md` (lộ trình thí điểm 3 tháng + change management / AI champions)
  4. `04-kpi-framework.md` (DORA + SPACE + intervention rate + \$/PR)

**Interfaces:**
- Consumes: `adlc_harness` + Blueprint từ Phase 3
- Produces: Bảng benchmark có giá trị thống kê + **Enterprise Consulting Kit (≥4 artifacts)**

- [ ] **Step 1:** Chạy **≥15 task × 3 runs** (tổng ≥45 lượt chạy, dùng `FAIL_TO_PASS` test tự động chấm) trên **harness của anh** VÀ đối chiếu trên cùng bộ task với **≥1–2 công cụ thực tế** (Claude Code / GitHub Copilot / Cursor / `aider` / `mini-swe-agent`).
- [ ] **Step 2:** Tổng hợp báo cáo thống kê: **Pass@1 (mean ± range)**, tỷ lệ can thiệp tay (*intervention rate*), **\$/task**, và **Failure Taxonomy (≥5 nhóm lỗi phổ biến)** để biết rõ khi nào doanh nghiệp nên mua công cụ thương mại, khi nào cần tự xây harness/MCP.
- [ ] **Step 3:** Hoàn thiện 4 tài liệu trong `consulting-kit/` dựa trên chính số liệu và bài học thực tế từ Phase 1–3. Commit & tag `v4.0-benchmark-kit`.

---

### Task 14 (Tuần 16 · 8–12h): Case Study #3, Lab Package #3 & Pilot Workshop (Capstone)

**Theory (~2h):** *Technical Pedagogy & Executive Storytelling* — Giải phẫu khái niệm (*Definition Anatomy*), trình bày *Trade-off* hướng quyết định cho CTO/EM, và cấu trúc workshop doanh nghiệp 1 ngày.

**Artifacts / Files:**
- Create: `docs/case-studies/03-enterprise-adlc-benchmark-roi.md`
- Create: `labs/lab-03-adlc-harness/`
- Create: `workshop/adlc-1day-deck.md` (khung workshop doanh nghiệp **1 ngày · 6 module**: RAG & Context → Evals → Data Governance/Security → Coding Agent First Principles → Enterprise ADLC Blueprint → Pilot & ROI)

**Interfaces:**
- Consumes: Toàn bộ kết quả & số liệu từ Phase 1–4
- Produces: **MV Case Study #3**, **Lab Package #3**, **Deck Workshop 1 ngày** + phản hồi từ buổi chạy thử thật

**Review Gate:** `yes (Exit Gate 3 — Hoàn thành lộ trình 16 tuần)`

- [ ] **Step 1:** Viết và xuất bản **MV Case Study #3** (≥1.500 từ): kiến trúc Worktree-in-Container, bảng benchmark so sánh với công cụ thương mại, Failure Taxonomy và bảng tính ROI. Đóng gói **Lab Package #3**.
- [ ] **Step 2:** Hoàn thiện khung **Workshop 1 ngày (6 module)** (tách được thành bản rút gọn 90 phút cho hội thảo/giới thiệu CTO).
- [ ] **Step 3:** Tổ chức **1 buổi Pilot Workshop** (online hoặc tại lớp/cộng đồng) với **≥10 người tham dự**, thu form đánh giá ẩn danh.
- [ ] **Step 4:** **Kiểm tra Exit Gate 3:**
  - Benchmark ≥15 task × 3 runs có so sánh ≥1 công cụ thương mại/OSS, có Pass@1 mean ± range & Failure Taxonomy ≥5 nhóm.
  - Luồng Issue → PR xanh CI chạy thành công ≥3 lần liên tiếp.
  - Consulting Kit đủ ≥4 artifact hoàn chỉnh; Lab Package #3 + MV Case Study #3 đã publish.
  - Pilot Workshop đạt ≥10 người tham dự với điểm feedback trung bình **≥4/5**. Tag `v4.1-2027-ready`.

---

## Bảng Dự Án Tham Chiếu Đã Cập Nhật

| Hạng mục | Repo / Tài liệu chuẩn | Ghi chú sử dụng |
|---|---|---|
| Phase 1 — Production RAG | `jamwithai/production-agentic-rag-course` | Theo sát kiến trúc, thay LLM adapter, MIT license |
| Phase 2 — RAG Evals | `vibrantlabsai/ragas` + Langfuse Datasets | Đã chuyển từ `explodinggradients/ragas` |
| Phase 2 — MCP | `modelcontextprotocol/python-sdk`, `modelcontextprotocol/servers` | Dùng FastMCP làm chuẩn |
| Phase 2 — Mini Agent | `SWE-agent/mini-swe-agent`, `Aider-AI/aider` | Học vòng lặp tối giản & cơ chế `grep-ast` repo map |
| Phase 3 — Runtime & Eval Harness | `OpenHands/OpenHands`, `SWE-bench/SWE-bench` | Đọc kiến trúc Sandbox & `FAIL_TO_PASS` harness |
| Phase 3 — PR Automation | `The-PR-Agent/pr-agent` | Community-owned, Apache-2.0 |

---

*Made by Anh Tu - Share to be share*
