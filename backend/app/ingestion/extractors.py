"""Bounded, local-only text extraction for supported source formats."""

from __future__ import annotations

import io
import zipfile
from dataclasses import dataclass

from docx import Document
from pypdf import PdfReader

from app.schemas.ingestion import IngestionSourceType

MAX_SOURCE_BYTES = 5 * 1024 * 1024
MAX_EXTRACTED_CHARACTERS = 1_000_000
MAX_DOCX_EXPANDED_BYTES = 20 * 1024 * 1024
MAX_PDF_PAGES = 200


@dataclass(frozen=True)
class ExtractedSource:
    source_type: IngestionSourceType
    text: str


class SourceExtractionError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def extract_source(source_type: IngestionSourceType, payload: bytes) -> ExtractedSource:
    if len(payload) > MAX_SOURCE_BYTES:
        raise SourceExtractionError("source_too_large", "The source file exceeds the size limit.")
    try:
        if source_type in {IngestionSourceType.TEXT, IngestionSourceType.MARKDOWN}:
            text = payload.decode("utf-8-sig", errors="strict")
        elif source_type == IngestionSourceType.JSON:
            text = payload.decode("utf-8-sig", errors="strict")
        elif source_type == IngestionSourceType.DOCX:
            text = _extract_docx(payload)
        elif source_type == IngestionSourceType.PDF:
            text = _extract_pdf(payload)
        else:
            raise SourceExtractionError(
                "unsupported_source", "This source type is not a file format."
            )
    except SourceExtractionError:
        raise
    except UnicodeDecodeError as exc:
        raise SourceExtractionError("invalid_utf8", "Text files must use UTF-8 encoding.") from exc
    except Exception as exc:
        raise SourceExtractionError(
            "document_extraction_failed", "The document could not be read."
        ) from exc
    if len(text) > MAX_EXTRACTED_CHARACTERS:
        raise SourceExtractionError(
            "extracted_text_too_large", "Extracted text exceeds the review size limit."
        )
    if not text.strip():
        code = "image_only_pdf" if source_type == IngestionSourceType.PDF else "empty_document"
        message = (
            "No selectable text was found. Image-only PDFs require a later OCR workflow."
            if source_type == IngestionSourceType.PDF
            else "The document contains no usable text."
        )
        raise SourceExtractionError(code, message)
    return ExtractedSource(source_type=source_type, text=text)


def _extract_docx(payload: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            members = archive.infolist()
            total_size = sum(item.file_size for item in members)
            if total_size > MAX_DOCX_EXPANDED_BYTES:
                raise SourceExtractionError(
                    "document_expansion_limit", "The DOCX document expands beyond the size limit."
                )
            if any(item.file_size > 0 and item.compress_size == 0 for item in members):
                raise SourceExtractionError("invalid_docx", "The DOCX document is malformed.")
            if any(
                item.file_size > 1024 * 1024 and item.file_size / max(item.compress_size, 1) > 100
                for item in members
            ):
                raise SourceExtractionError(
                    "document_expansion_ratio", "The DOCX document has an unsafe expansion ratio."
                )
            names = {item.filename for item in members}
            if "[Content_Types].xml" not in names or "word/document.xml" not in names:
                raise SourceExtractionError("invalid_docx", "The DOCX document is malformed.")
    except zipfile.BadZipFile as exc:
        raise SourceExtractionError("invalid_docx", "The DOCX document is malformed.") from exc

    document = Document(io.BytesIO(payload))
    lines: list[str] = []
    for block in document.iter_inner_content():
        if hasattr(block, "rows"):
            lines.extend(" | ".join(cell.text.strip() for cell in row.cells) for row in block.rows)
        else:
            text = block.text.strip()
            if text:
                lines.append(text)
    return "\n".join(lines)


def _extract_pdf(payload: bytes) -> str:
    if not payload.startswith(b"%PDF-"):
        raise SourceExtractionError("invalid_pdf", "The PDF document is malformed.")
    reader = PdfReader(io.BytesIO(payload), strict=True)
    if reader.is_encrypted:
        raise SourceExtractionError("encrypted_pdf", "Encrypted PDFs are not supported.")
    if len(reader.pages) > MAX_PDF_PAGES:
        raise SourceExtractionError("pdf_page_limit", "The PDF exceeds the page limit.")
    lines = []
    for page in reader.pages:
        text = page.extract_text() or ""
        if text.strip():
            lines.append(text)
        if sum(len(item) for item in lines) > MAX_EXTRACTED_CHARACTERS:
            raise SourceExtractionError(
                "extracted_text_too_large", "Extracted text exceeds the review size limit."
            )
    return "\n".join(lines)
