"""Offline source ingestion and human-reviewed curriculum endpoints."""

# FastAPI dependency declarations intentionally use call expressions.
# ruff: noqa: B008

from __future__ import annotations

from collections.abc import Callable
from urllib.parse import quote
from uuid import UUID

import anyio
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.api.mappers import course_response
from app.core.config import Settings
from app.db import get_session_factory
from app.dependencies import database_session
from app.ingestion.extractors import MAX_SOURCE_BYTES
from app.schemas.ingestion import (
    CurriculumReview,
    IngestionConfirmation,
    IngestionConfirmationResponse,
    IngestionDetail,
    IngestionListResponse,
    IngestionSummary,
    PastedTextRequest,
)
from app.services_ingestion import IngestionService

router = APIRouter(prefix="/api/v1/ingestions", tags=["ingestions"])
MAX_REVIEW_BODY_BYTES = 5 * 1024 * 1024


def service(request: Request, session: Session = Depends(database_session)) -> IngestionService:
    settings: Settings = request.app.state.settings
    return IngestionService(session, settings, request.app.state.ingestion_extraction_limiter)


def _run_service_operation(request: Request, operation: Callable[[IngestionService], object]):
    settings: Settings = request.app.state.settings
    with get_session_factory()() as session:
        ingestions = IngestionService(
            session, settings, request.app.state.ingestion_extraction_limiter
        )
        return operation(ingestions)


async def _offload_service_operation(
    request: Request, operation: Callable[[IngestionService], object]
):
    async with request.app.state.ingestion_api_semaphore:
        return await anyio.to_thread.run_sync(_run_service_operation, request, operation)


async def _bounded_body(request: Request, maximum: int) -> bytes:
    declared = request.headers.get("content-length")
    if declared:
        try:
            if int(declared) > maximum:
                raise HTTPException(status_code=413, detail="Request body exceeds its limit")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid content length") from exc
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > maximum:
            raise HTTPException(status_code=413, detail="Request body exceeds its limit")
        body.extend(chunk)
    return bytes(body)


@router.post("/text", response_model=IngestionSummary, status_code=status.HTTP_201_CREATED)
async def create_text(request: Request):
    raw = await _bounded_body(request, MAX_REVIEW_BODY_BYTES)
    try:
        source = PastedTextRequest.model_validate_json(raw)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail="Invalid pasted-text request") from exc
    return await _offload_service_operation(
        request, lambda ingestions: ingestions.create_text(source)
    )


@router.post("/file", response_model=IngestionSummary, status_code=status.HTTP_201_CREATED)
async def create_file(
    request: Request,
    filename: str = Query(min_length=1, max_length=1024),
):
    payload = await _bounded_body(request, MAX_SOURCE_BYTES)
    if not payload:
        raise HTTPException(status_code=422, detail="The uploaded file is empty")
    return await _offload_service_operation(
        request, lambda ingestions: ingestions.create_file(filename, payload)
    )


@router.get("", response_model=IngestionListResponse)
def list_ingestions(
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    ingestions: IngestionService = Depends(service),
):
    return ingestions.list(limit=limit, offset=offset)


@router.get("/{ingestion_id}", response_model=IngestionDetail)
def get_ingestion(ingestion_id: UUID, ingestions: IngestionService = Depends(service)):
    return ingestions.get(ingestion_id)


@router.get("/{ingestion_id}/source", response_class=Response)
def get_original_source(ingestion_id: UUID, ingestions: IngestionService = Depends(service)):
    source = ingestions.read_source_file(ingestion_id)
    record = ingestions.get(ingestion_id)
    filename = record.original_filename or "course-source"
    encoded = quote(filename, safe="")
    media_type = {
        "pdf": "application/pdf",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "json": "application/json; charset=utf-8",
        "markdown": "text/markdown; charset=utf-8",
        "txt": "text/plain; charset=utf-8",
        "pasted_text": "text/plain; charset=utf-8",
    }[record.source_type]
    return Response(
        content=source,
        media_type=media_type,
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{encoded}"},
    )


@router.patch("/{ingestion_id}/review", response_model=IngestionDetail)
async def update_review(
    ingestion_id: UUID,
    request: Request,
):
    raw = await _bounded_body(request, MAX_REVIEW_BODY_BYTES)
    try:
        review = CurriculumReview.model_validate_json(raw)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail="Invalid curriculum review") from exc
    return await _offload_service_operation(
        request, lambda ingestions: ingestions.update_review(ingestion_id, review)
    )


@router.post(
    "/{ingestion_id}/confirm",
    response_model=IngestionConfirmationResponse,
    status_code=status.HTTP_201_CREATED,
)
def confirm_ingestion(
    ingestion_id: UUID,
    request: IngestionConfirmation,
    response: Response,
    ingestions: IngestionService = Depends(service),
):
    record, course, already_confirmed = ingestions.confirm(ingestion_id, request.expected_revision)
    if already_confirmed:
        response.status_code = status.HTTP_200_OK
    return IngestionConfirmationResponse(
        ingestion=ingestions.get(ingestion_id),
        course=course_response(course),
        already_confirmed=already_confirmed,
    )


@router.post("/{ingestion_id}/cancel", response_model=IngestionDetail)
def cancel_ingestion(
    ingestion_id: UUID,
    request: IngestionConfirmation,
    ingestions: IngestionService = Depends(service),
):
    return ingestions.cancel(ingestion_id, request.expected_revision)
