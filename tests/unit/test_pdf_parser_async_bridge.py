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
    sys.modules.pop("src.services.pdf_parser.parser", None)

    from src.services.pdf_parser.parser import PDFParserService

    service = PDFParserService(max_pages=30, max_file_size_mb=20)
    result = asyncio.run(service.parse_pdf(pdf_file))
    assert result == expected
