# Week 02 Notes: Document Parsing Theory & Docling CPU Trade-offs (Case Study #1 Input)

Tài liệu ghi nhận phần Lý thuyết *Just-in-Time* (**Document Parsing Theory**), số liệu thực đo trên cụm **Airflow 2.10.3 + Docling + External Supabase PostgreSQL**, các bài học thực chiến trong quá trình triển khai và phân tích đánh đổi (*Trade-offs*) phục vụ **Case Study #1 (Tuần 05)**.

---

## 1. Document Parsing Theory (Definition Anatomy)

### Định nghĩa chuẩn
> **Layout-aware Document Parsing** là quá trình chuyển đổi tài liệu phi cấu trúc (như PDF học thuật, báo cáo tài chính) thành biểu diễn có cấu trúc ngữ nghĩa bằng cách kết hợp **phân tích bố cục trang (Layout Analysis)**, **khôi phục thứ tự đọc (Reading Order Reconstruction)** và **nhận diện cấu trúc bảng/tiêu đề (Table & Section Structure Recognition)** trước khi đưa vào tầng Chunking của hệ thống RAG.

### Giải phẫu định nghĩa (Definition Anatomy)
- **Layout Analysis (Phân tích bố cục):** Dùng mô hình thị giác máy tính (ví dụ: Docling Layout Model) để phân vùng từng hộp tọa độ (*bounding box*) trên trang thành đúng nhãn: `title`, `section_header`, `text`, `table`, `figure`, `footnote`, `page_header`.
- **Reading Order Reconstruction (Khôi phục thứ tự đọc):** Tài liệu khoa học arXiv thường trình bày dạng **2 cột (two-column)**. Nếu đọc tuyến tính theo tọa độ Y từ trái sang phải, dòng cuối cột trái bị trộn lẫn với dòng đầu cột phải, phá hủy hoàn toàn ngữ nghĩa câu.
- **Table & Section Structure Recognition (Nhận diện bảng & phân cấp mục):** Bảng số liệu thực nghiệm (ví dụ: mô hình TableFormer trong Docling) cần giữ nguyên mối quan hệ hàng–cột; tiêu đề mục (`section_header`) cho phép **Section-aware Chunking** ở Tuần 03 thay vì cắt mù theo số ký tự cố định.

### Root Cause Analysis: Vì sao Naive PDF Extraction làm gãy RAG ngay từ đầu vào?
Trước khi có các parser nhận diện bố cục (Docling, Marker, Unstructured hi-res), đa số pipeline RAG dùng `pypdf` / `PyPDF2` hoặc OCR thuần:
1. **Gãy thứ tự đọc 2 cột:** Trộn chữ giữa hai cột làm vector embedding bị nhiễu ngữ nghĩa (*semantic corruption*).
2. **Mất cấu trúc bảng & tiêu đề:** Toàn bộ bảng benchmark bị phẳng hóa thành chuỗi số vô nghĩa; LLM không thể trả lời chính xác câu hỏi so sánh số liệu và dễ sinh ảo giác (*hallucination*).
3. **Lẫn nhiễu header/footer/số trang:** Lặp lại tiêu đề trang ở giữa đoạn văn cắt đứt ngữ cảnh của chunk.

---

## 2. Kiến Trúc Ingestion Pipeline Thực Tế (Tuần 02)

```mermaid
flowchart LR
    CONF["airflow dags test / trigger<br/>(max_results, from_date, to_date,<br/>skip_indexing=true)"] --> AF

    subgraph LOCAL["Local Docker (--profile local-airflow)"]
        AF["rag-airflow (Airflow 2.10.3)<br/>concurrency=1, 60p / 35MB"]
        CACHE[("Volume: docling_cache<br/>(/opt/airflow/.cache/huggingface)")]
        PDFS[("data/arxiv_pdfs/<br/>(gitignored, 0 PDF in Git)")]
        AF <--> CACHE
        AF <--> PDFS
    end

    ARXIV["arXiv Atom API<br/>(cs.AI, delay >= 3s)"] -->|"Metadata + PDF"| AF
    AF -->|"DoclingParser<br/>(asyncio.to_thread)"| PG[("External PostgreSQL<br/>(Supabase · Table: papers)")]
    PG --> VERIFY["scripts/verify_week02_ingestion.py"]
```

---

## 3. Số Liệu Thực Đo Trên Mac (Pilot 10 Bài Báo `cs.AI`)

### 3.1. So sánh Trước & Sau Khi Tinh Chỉnh Tham Số Docling

| Chỉ số | Pilot 1 (Mặc định repo: `30p / 20MB`, `concurrency=1`) | Thử nghiệm `concurrency=2` (`80p / 50MB`) | Pilot 2 (Chuẩn hóa: `60p / 35MB`, `concurrency=1`) |
|---|---|---|---|
| **Tổng số bài xử lý** | 10 bài `cs.AI` | 15 bài (lượt scheduled) | **10 bài `cs.AI`** |
| **Parse thành công (`pdf_processed=True`, có `sections`)** | 4 / 10 (**40%**) | 12 / 15 rồi dừng do **OOM (`SIGKILL -9`)** | **10 / 10 (100%)** |
| **Tỷ lệ lỗi / bỏ qua (`parse_failure_rate_pct`)** | 60.0% (6 bài bị skip do >30 trang hoặc >20 MB) | OOM Killer ở bài thứ 13 | **0.0%** (đạt chuẩn `<5%`) |
| **Số section trung bình / bài** | 30.75 | — | **38.30** |
| **Độ dài text trung bình / bài** | 78,136 ký tự | — | **118,182 ký tự** (~20,000 từ) |
| **Tổng thời gian chạy DAG (warm cache)** | 3m 17s (chỉ parse 4 bài ngắn) | Dừng ở phút ~9 | **14m 05s** (parse đủ cả 10 bài dài tới 49 trang) |
| **RAM đỉnh `rag-airflow` (`docker stats`)** | ~2.97 GiB / 7.65 GiB | >5.5 GiB (tràn trần 7.65 GiB cùng `api` + `opensearch`) | **~2.97–3.2 GiB / 7.65 GiB (an toàn)** |
| **Tải lại model khi recreate container** | Lần đầu tải ~530 MB–1.5 GB vào `docling_cache` | 0 MB (tái dùng volume `docling_cache`) | **0 MB** (NET I/O chỉ ~16 MB cho PDF) |

### 3.2. Phân Bố Thời Gian Parse Từng Bài Trên CPU (Pilot 2 — 10/10 Thành Công)

| # | `arxiv_id` | Thời gian Docling (giây) | Ghi chú thực tế |
|---|---|---:|---|
| 1 | `2612.29411v1` | 10.05 s | Bài ngắn, ít bảng |
| 2 | `2612.29410v1` | 26.50 s | Độ dài chuẩn |
| 3 | `2612.29437v1` | 39.54 s | Độ dài chuẩn |
| 4 | `2612.29405v1` | 39.54 s | 49 trang (trước đây bị skip ở mức 30p) |
| 5 | `2612.29416v1` | 46.34 s | Độ dài chuẩn |
| 6 | `2612.29424v1` | 59.73 s | Nhiều bảng / công thức |
| 7 | `2612.29421v1` | 68.68 s | File nặng 21.1 MB (trước đây bị skip ở mức 20MB) |
| 8 | `2612.29403v1` | 122.70 s | 31 trang, nhiều bảng phức tạp |
| 9 | `2612.29399v1` | 177.16 s | 49 trang, nhiều bảng/hình |
| 10 | `2612.29444v1` | 202.11 s | Bài dài nhất trong lô |
| **Tổng / Trung bình** | **10 bài** | **792.35 s (TB: 79.2 s/bài · Median: 53.0 s)** | **0 lỗi · 0 skip · 0 PDF trong Git** |

---

## 4. Ba Bài Học Production Phát Hiện Khi Chạy Thật

1. **Bug `await` hàm đồng bộ trong repo gốc (`src/services/pdf_parser/parser.py`):** `DoclingParser.parse_pdf` là hàm đồng bộ CPU-bound, nhưng `PDFParserService.parse_pdf` lại gọi trực tiếp `await self.docling_parser.parse_pdf(pdf_path)`, gây lỗi `object PdfContent can't be used in 'await' expression` và chặn event loop khiến `httpx` timeout tải PDF. **Cách xử lý:** Bọc qua `await asyncio.to_thread(self.docling_parser.parse_pdf, pdf_path)`.
2. **Ngưỡng mặc định `30 trang / 20 MB` quá hẹp cho arXiv `cs.AI` hiện đại:** 6/10 bài mới nhất có phụ lục dài (31–49 trang) hoặc hình độ phân giải cao (>20 MB). Nâng lên `PDF_PARSER__MAX_PAGES=60` và `PDF_PARSER__MAX_FILE_SIZE_MB=35` kéo tỷ lệ thành công từ **40% → 100%**.
3. **Bẫy OOM (`SIGKILL -9`) khi tăng song song Docling trên CPU:** Tăng `ARXIV__MAX_CONCURRENT_PARSING` từ `1` lên `2` làm 2 pipeline PyTorch chạy đồng thời, cộng với `rag-api` (~0.9 GiB) + `rag-opensearch` (~1.0 GiB) vượt ngưỡng 7.65 GiB của Docker Desktop và bị Linux OOM Killer chấm dứt task. **Bài học:** Trên máy cá nhân RAM 8–16 GB, bắt buộc giữ `max_concurrent_parsing=1` (tối ưu bằng batch nhỏ hoặc đẩy sang GPU worker khi scale lên hàng nghìn tài liệu).

---

## 5. Phân Tích Trade-off (Critical Thinking)

| Giải pháp Parsing | Chất lượng bố cục & bảng | Tốc độ / Throughput | Chi phí hạ tầng | Data Residency / Bảo mật | Khi nào nên chọn? |
|---|---|---|---|---|---|
| **Docling CPU** (`do_ocr=False`, `do_table_structure=True`) | **Rất cao** (giữ section hierarchy, bảng, reading order 2 cột) | **Chậm** (~53s median, ~79s TB/bài; ~45–50 bài/giờ ở `concurrency=1`) | **0 USD API**, chỉ tốn RAM local (~3 GiB) | **100% nội bộ** (không gửi PDF ra ngoài) | Batch offline ban đêm (Airflow), corpus vừa (50–500 tài liệu), bài toán nhạy cảm dữ liệu. |
| **PyPDF / PyMuPDF** (text extraction thuần) | **Thấp** với PDF 2 cột & bảng phức tạp | **Cực nhanh** (<0.5s/bài) | Rất thấp (~100 MB RAM) | 100% nội bộ | Tài liệu 1 cột đơn giản, không có bảng, cần real-time upload từ người dùng. |
| **Docling trên GPU** (L4 / T4 / Apple MPS native) | **Rất cao** (tương đương CPU) | **Nhanh gấp 5–10×** (~5–15s/bài) | Thuê GPU cloud hoặc chạy native ngoài Docker Mac | 100% nội bộ / VPC riêng | Doanh nghiệp ingest hàng nghìn PDF/ngày cần SLA ngắn. |
| **Cloud Vision / Multimodal OCR** (Mistral OCR, Gemini, LlamaParse) | **Rất cao** (tốt cả PDF scan, chữ viết tay, biểu đồ) | **Nhanh** (song song hóa theo API rate limit) | Trả phí theo trang ($1–$3 / 1.000 trang) | **Gửi file ra bên thứ ba** (cần kiểm tra NDA / Data Residency) | Tài liệu public hoặc doanh nghiệp đã ký DPA/Enterprise zero-retention. |

---

## 6. Hướng Dẫn Chạy Full Batch ≥50 Bài Báo Khi Thực Hành

Khi anh thực hành nạp đủ **≥50 bài báo** cho Exit Gate Tuần 02 (dự kiến ~60–75 phút trên CPU ở `concurrency=1`, có thể chạy nền), thực hiện 2 lệnh sau:

```bash
# 1. Chạy nạp 55 bài báo cs.AI mới nhất (upsert idempotent theo arxiv_id, không nhân đôi 10 bài đã có)
docker exec rag-airflow airflow dags test arxiv_paper_ingestion 2026-12-20 \
  --conf '{"max_results": 55, "from_date": "20240101", "to_date": "20261220", "skip_indexing": true}'

# 2. Kiểm chứng Exit Gate Tuần 02 (>=50 bài có sections, tỷ lệ lỗi <5%) & xác nhận 0 PDF trong Git
.venv/bin/python scripts/verify_week02_ingestion.py --min-papers 50 --max-failure-rate 5.0
git ls-files data/
```

---

*Made by Anh Tu - Share to be share*

