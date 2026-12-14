"""Course-scoped offline existing-material import routes."""

# FastAPI dependency declarations intentionally use call expressions.
# ruff: noqa: B008

from __future__ import annotations

from urllib.parse import quote
from uuid import UUID

import anyio
from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.dependencies import database_session
from app.schemas.imports import (
    ImportConfirmation,
    ImportCreate,
    ImportDetail,
    ImportedFilesResponse,
    ImportListResponse,
    ImportOptions,
    ImportReview,
    ImportScan,
    ImportSummary,
)
from app.services import DomainError
from app.services_imports import CourseImportService

router = APIRouter(prefix="/api/v1/courses/{course_id}", tags=["course imports"])
MAX_UPLOAD_BYTES = 10 * 1024 * 1024


def service(request: Request, session: Session = Depends(database_session)) -> CourseImportService:
    return CourseImportService(
        session,
        request.app.state.settings,
        request.app.state.import_scan_limiter,
        request.app.state.import_operation_limiter,
    )


def bounded_upload_path(relative_path: str) -> str:
    value = relative_path.replace("\\", "/")
    if (
        not value
        or "\x00" in value
        or value.startswith("/")
        or (len(value) > 1 and value[1] == ":")
        or any(part in {"", ".", ".."} for part in value.split("/"))
        or len(value) > 1024
    ):
        raise DomainError("Upload path must be a safe relative path")
    return value


@router.get("/imports/options", response_model=ImportOptions)
def get_options(imports: CourseImportService = Depends(service)):
    return imports.options()


@router.post("/imports", response_model=ImportSummary, status_code=status.HTTP_201_CREATED)
def create_import(
    course_id: UUID, request: ImportCreate, imports: CourseImportService = Depends(service)
):
    return imports.create(course_id, request)


@router.get("/imports", response_model=ImportListResponse)
def list_imports(
    course_id: UUID,
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    imports: CourseImportService = Depends(service),
):
    return imports.list_imports(course_id, limit, offset)


@router.get("/imports/{import_id}", response_model=ImportDetail)
def get_import(course_id: UUID, import_id: UUID, imports: CourseImportService = Depends(service)):
    return imports.detail(course_id, import_id)


@router.post("/imports/{import_id}/files", response_model=ImportSummary, status_code=201)
async def upload_file(
    course_id: UUID,
    import_id: UUID,
    request: Request,
    relative_path: str = Query(min_length=1, max_length=1024),
    expected_revision: int = Query(ge=1),
):
    declared = request.headers.get("content-length")
    if declared:
        try:
            if int(declared) > MAX_UPLOAD_BYTES:
                raise DomainError("Uploaded file exceeds the per-file limit")
        except ValueError as exc:
            raise DomainError("Invalid content length") from exc
    chunks = bytearray()
    async for chunk in request.stream():
        if len(chunks) + len(chunk) > MAX_UPLOAD_BYTES:
            raise DomainError("Uploaded file exceeds the per-file limit")
        chunks.extend(chunk)
    settings: Settings = request.app.state.settings
    relative = bounded_upload_path(relative_path)

    def upload():
        from app.db import get_session_factory

        with get_session_factory()() as session:
            return CourseImportService(
                session,
                settings,
                request.app.state.import_scan_limiter,
                request.app.state.import_operation_limiter,
            ).upload(course_id, import_id, relative, bytes(chunks), expected_revision)

    return await anyio.to_thread.run_sync(upload)


@router.post("/imports/{import_id}/scan", response_model=ImportDetail)
def scan_import(
    course_id: UUID,
    import_id: UUID,
    request: ImportScan,
    imports: CourseImportService = Depends(service),
):
    return imports.scan(course_id, import_id, request.expected_revision)


@router.patch("/imports/{import_id}/review", response_model=ImportDetail)
def review_import(
    course_id: UUID,
    import_id: UUID,
    request: ImportReview,
    imports: CourseImportService = Depends(service),
):
    return imports.review(course_id, import_id, request)


@router.post("/imports/{import_id}/confirm", response_model=ImportDetail)
def confirm_import(
    course_id: UUID,
    import_id: UUID,
    request: ImportConfirmation,
    imports: CourseImportService = Depends(service),
):
    return imports.confirm(course_id, import_id, request.expected_revision)


@router.post("/imports/{import_id}/cancel", response_model=ImportDetail)
def cancel_import(
    course_id: UUID,
    import_id: UUID,
    request: ImportConfirmation,
    imports: CourseImportService = Depends(service),
):
    return imports.cancel(course_id, import_id, request.expected_revision)


@router.get("/imported-files", response_model=ImportedFilesResponse)
def list_imported_files(
    course_id: UUID,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    imports: CourseImportService = Depends(service),
):
    return imports.imported_files(course_id, limit, offset)


@router.post("/imported-files/{file_id}/verify")
def verify_imported_file(
    course_id: UUID, file_id: UUID, imports: CourseImportService = Depends(service)
):
    return imports.verify_file(course_id, file_id)


@router.get("/imported-files/{file_id}/content")
def get_imported_file(
    course_id: UUID, file_id: UUID, imports: CourseImportService = Depends(service)
):
    stream, media_type, filename = imports.open_file(course_id, file_id)

    def content():
        try:
            while chunk := stream.read(1024 * 1024):
                yield chunk
        finally:
            stream.close()

    return StreamingResponse(
        content(),
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename, safe='')}",
            "X-Original-Media-Type": media_type,
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/technical-context/revisions")
def list_context_revisions(
    course_id: UUID,
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    imports: CourseImportService = Depends(service),
):
    return imports.context_revisions(course_id, limit, offset)
