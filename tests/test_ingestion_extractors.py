import io
import zipfile
from pathlib import Path
from threading import BoundedSemaphore
from uuid import uuid4

import pytest
from app.ingestion.extractors import (
    MAX_EXTRACTED_CHARACTERS,
    MAX_SOURCE_BYTES,
    SourceExtractionError,
    extract_source,
    extract_source_isolated,
)
from app.ingestion.parser import parse_json_outline
from app.ingestion.storage import IngestionSourceStore, SourceStorageError
from app.schemas.ingestion import IngestionSourceType
from docx import Document
from pypdf import PdfWriter


def _text_pdf(text: str) -> bytes:
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("ascii")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    output = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for index, body in enumerate(objects, 1):
        offsets.append(len(output))
        output.extend(f"{index} 0 obj\n".encode() + body + b"\nendobj\n")
    xref_offset = len(output)
    output.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode())
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode())
    output.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF".encode()
    )
    return bytes(output)


def test_extracts_utf8_text_and_markdown_exactly():
    text = "\ufeff课程标题\r\n项目一：工业视觉\r\n"
    extracted = extract_source(IngestionSourceType.TEXT, text.encode("utf-8"))
    assert extracted.text == text.removeprefix("\ufeff")
    markdown = "# 课程\n\n- 项目 1：OpenCV\n"
    assert extract_source(IngestionSourceType.MARKDOWN, markdown.encode()).text == markdown


def test_extracts_docx_paragraphs_and_tables():
    document = Document()
    document.add_paragraph("课程标题")
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "项目一"
    table.cell(0, 1).text = "任务一"
    payload = io.BytesIO()
    document.save(payload)

    extracted = extract_source(IngestionSourceType.DOCX, payload.getvalue())
    assert extracted.text == "课程标题\n项目一 | 任务一"


def test_extracts_text_pdf_and_reports_image_only_pdf():
    readable = extract_source(IngestionSourceType.PDF, _text_pdf("Course outline"))
    assert "Course outline" in readable.text

    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    empty = io.BytesIO()
    writer.write(empty)
    with pytest.raises(SourceExtractionError, match="Image-only"):
        extract_source(IngestionSourceType.PDF, empty.getvalue())


@pytest.mark.parametrize(
    ("source_type", "payload", "code"),
    [
        (IngestionSourceType.TEXT, b"\xff", "invalid_utf8"),
        (IngestionSourceType.DOCX, b"not a zip", "invalid_docx"),
        (IngestionSourceType.PDF, b"not a pdf", "invalid_pdf"),
    ],
)
def test_invalid_documents_return_bounded_safe_errors(source_type, payload, code):
    with pytest.raises(SourceExtractionError) as caught:
        extract_source(source_type, payload)
    assert caught.value.code == code
    assert str(caught.value) not in payload.decode("utf-8", errors="ignore")


def test_malformed_json_is_reported_by_structured_parser():
    with pytest.raises(SourceExtractionError) as caught:
        parse_json_outline("{bad")
    assert caught.value.code == "malformed_json"


def test_rejects_oversized_input_and_docx_expansion():
    with pytest.raises(SourceExtractionError) as caught:
        extract_source(IngestionSourceType.TEXT, b"a" * (MAX_SOURCE_BYTES + 1))
    assert caught.value.code == "source_too_large"

    payload = io.BytesIO()
    with zipfile.ZipFile(payload, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "x")
        archive.writestr("word/document.xml", "x" * (MAX_SOURCE_BYTES * 5))
    with pytest.raises(SourceExtractionError) as caught:
        extract_source(IngestionSourceType.DOCX, payload.getvalue())
    assert caught.value.code == "document_expansion_limit"

    with pytest.raises(SourceExtractionError) as caught:
        extract_source(
            IngestionSourceType.TEXT,
            ("x" * (MAX_EXTRACTED_CHARACTERS + 1)).encode("utf-8"),
        )
    assert caught.value.code == "extracted_text_too_large"


def test_isolated_worker_handles_timeout_and_bounded_concurrency():
    limiter = BoundedSemaphore(1)
    result = extract_source_isolated(
        IngestionSourceType.TEXT,
        b"offline text",
        timeout_seconds=10,
        memory_limit_mb=512,
        concurrency_limiter=limiter,
    )
    assert result.text == "offline text"

    assert limiter.acquire(blocking=False)
    try:
        with pytest.raises(SourceExtractionError) as caught:
            extract_source_isolated(
                IngestionSourceType.TEXT,
                b"queued text",
                timeout_seconds=0.01,
                memory_limit_mb=512,
                concurrency_limiter=limiter,
            )
        assert caught.value.code == "extraction_capacity_timeout"
    finally:
        limiter.release()

    with pytest.raises(SourceExtractionError) as caught:
        extract_source_isolated(
            IngestionSourceType.TEXT,
            b"timeout test",
            timeout_seconds=0.000001,
            memory_limit_mb=512,
            concurrency_limiter=BoundedSemaphore(1),
        )
    assert caught.value.code == "extraction_timeout"

    with pytest.raises(SourceExtractionError) as caught:
        extract_source_isolated(
            IngestionSourceType.TEXT,
            b"x" * (MAX_SOURCE_BYTES + 1),
            timeout_seconds=1,
            memory_limit_mb=128,
            concurrency_limiter=BoundedSemaphore(1),
        )
    assert caught.value.code == "source_too_large"


def test_isolated_extraction_enforces_timeout_capacity_and_resource_errors():
    limiter = BoundedSemaphore(1)
    result = extract_source_isolated(
        IngestionSourceType.TEXT,
        b"local source",
        timeout_seconds=10,
        memory_limit_mb=512,
        concurrency_limiter=limiter,
    )
    assert result.text == "local source"

    limiter.acquire()
    try:
        with pytest.raises(SourceExtractionError) as caught:
            extract_source_isolated(
                IngestionSourceType.TEXT,
                b"source",
                timeout_seconds=0.01,
                memory_limit_mb=512,
                concurrency_limiter=limiter,
            )
        assert caught.value.code == "extraction_capacity_timeout"
    finally:
        limiter.release()

    with pytest.raises(SourceExtractionError) as caught:
        extract_source_isolated(
            IngestionSourceType.TEXT,
            b"x" * (MAX_SOURCE_BYTES + 1),
            timeout_seconds=1,
            memory_limit_mb=128,
            concurrency_limiter=BoundedSemaphore(1),
        )
    assert caught.value.code == "source_too_large"

    with pytest.raises(SourceExtractionError) as caught:
        extract_source_isolated(
            IngestionSourceType.TEXT,
            b"source",
            timeout_seconds=0.000001,
            memory_limit_mb=512,
            concurrency_limiter=BoundedSemaphore(1),
        )
    assert caught.value.code == "extraction_timeout"


def test_storage_ignores_filename_and_rejects_path_and_symlink_escape(tmp_path):
    store = IngestionSourceStore(tmp_path / "ingestions")

    ingestion_id = uuid4()
    reference = store.write(ingestion_id, ".txt", b"course")
    assert store.read(reference) == b"course"
    with pytest.raises(SourceStorageError):
        store.read("../../outside.txt")
    with pytest.raises(SourceStorageError):
        store.read("aa/../outside.txt")

    outside = tmp_path / "outside.txt"
    outside.write_bytes(b"private")
    link = tmp_path / "ingestions" / reference
    link.unlink()
    link.symlink_to(outside)
    with pytest.raises(SourceStorageError):
        store.read(reference)
    assert outside.read_bytes() == b"private"


def test_interrupted_storage_write_removes_temporary_file(tmp_path, monkeypatch):
    store = IngestionSourceStore(tmp_path / "ingestions")
    original_open = Path.open

    def fail_temp_open(path, *args, **kwargs):
        if path.name.endswith(".tmp"):
            raise OSError("simulated interrupted write")
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", fail_temp_open)
    with pytest.raises(SourceStorageError):
        store.write(uuid4(), ".txt", b"source")
    assert list((tmp_path / "ingestions").rglob("*.tmp")) == []
    assert list((tmp_path / "ingestions").rglob("*.txt")) == []


def test_storage_write_failure_removes_incomplete_temporary_file(tmp_path, monkeypatch):
    store = IngestionSourceStore(tmp_path / "ingestions")
    original_open = Path.open

    def fail_temp_open(path, *args, **kwargs):
        if path.name.endswith(".tmp"):
            raise OSError("simulated interrupted write")
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", fail_temp_open)
    with pytest.raises(SourceStorageError):
        store.write(uuid4(), ".txt", b"source")
    monkeypatch.setattr(Path, "open", original_open)
    assert list((tmp_path / "ingestions").rglob("*.tmp")) == []
    assert list((tmp_path / "ingestions").rglob("*.txt")) == []
