"""Regression test for PDFParserService async-to-sync bridge with DoclingParser."""

import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace

from src.schemas.pdf_parser.models import PaperSection, ParserType, PdfContent


def test_pdf_parser_service_handles_sync_docling_parser_without_await_error(tmp_path, monkeypatch):
    pdf_file = tmp_path / "sample.pdf"
    pdf_file.write_bytes(b"%PDF-1.4\nbody")

    expected = PdfContent(
        sections=[PaperSection(title="Intro", content="Hello world")],
        figures=[],
        tables=[],
        raw_text="Intro\nHello world",
        references=[],
        parser_used=ParserType.DOCLING,
        metadata={"source": "docling"},
    )

    class _FakeSyncDocling:
        def __init__(self, **_kwargs):
            pass

        def parse_pdf(self, path: Path) -> PdfContent:
            assert path == pdf_file
            return expected

    monkeypatch.setitem(
        sys.modules,
        "src.services.pdf_parser.docling",
        SimpleNamespace(DoclingParser=_FakeSyncDocling),
    )
    monkeypatch.delitem(sys.modules, "src.services.pdf_parser.parser", raising=False)

    from src.services.pdf_parser.parser import PDFParserService

    service = PDFParserService(max_pages=30, max_file_size_mb=20)
    result = asyncio.run(service.parse_pdf(pdf_file))
    assert result == expected
    monkeypatch.delitem(sys.modules, "src.services.pdf_parser.parser", raising=False)


def test_pdf_parser_service_returns_none_when_docling_skips_oversized_pdf(tmp_path, monkeypatch):
    pdf_file = tmp_path / "oversized.pdf"
    pdf_file.write_bytes(b"%PDF-1.4\noversized")

    class _FakeSkippingDocling:
        def __init__(self, **_kwargs):
            pass

        def parse_pdf(self, path: Path):
            return None

    monkeypatch.setitem(
        sys.modules,
        "src.services.pdf_parser.docling",
        SimpleNamespace(DoclingParser=_FakeSkippingDocling),
    )
    monkeypatch.delitem(sys.modules, "src.services.pdf_parser.parser", raising=False)

    from src.services.pdf_parser.parser import PDFParserService

    service = PDFParserService(max_pages=30, max_file_size_mb=20)
    result = asyncio.run(service.parse_pdf(pdf_file))
    assert result is None
    monkeypatch.delitem(sys.modules, "src.services.pdf_parser.parser", raising=False)

