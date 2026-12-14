"""Contracts for local existing-material import and technical continuity."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ImportContract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ImportCreate(ImportContract):
    source_type: Literal["uploads", "local"]
    source_label: str = Field(min_length=1, max_length=255)
    root_id: str | None = Field(default=None, max_length=80)
    relative_directory: str | None = Field(default=None, max_length=1024)


class ImportScan(ImportContract):
    expected_revision: int = Field(ge=1, strict=True)


class FileAssociationInput(ImportContract):
    scope: Literal["course", "project", "task"]
    project_id: UUID | None = None
    task_id: UUID | None = None


class FileReviewInput(ImportContract):
    id: UUID
    action: Literal["skip", "managed", "reference"]
    associations: list[FileAssociationInput] = Field(default_factory=list, max_length=100)


class FactReviewInput(ImportContract):
    key: str = Field(min_length=1, max_length=120)
    value: Any
    source_file_id: UUID | None = None
    origin: Literal["extracted", "user", "proposed"] = "extracted"
    decision: Literal["accept", "reject"]
    resolve_conflict: bool = False


class ImportReview(ImportContract):
    expected_revision: int = Field(ge=1, strict=True)
    expected_context_revision: int = Field(ge=1, strict=True)
    files: list[FileReviewInput] = Field(max_length=10000)
    facts: list[FactReviewInput] = Field(default_factory=list, max_length=2000)


class ImportConfirmation(ImportContract):
    expected_revision: int = Field(ge=1, strict=True)


class ImportSummary(ImportContract):
    id: UUID
    course_id: UUID
    revision: int
    source_type: str
    source_label: str
    status: str
    file_count: int
    total_bytes: int
    warnings: list[str]
    scanned_at: datetime | None
    confirmed_at: datetime | None


class ImportedFileResponse(ImportContract):
    id: UUID
    relative_path: str
    original_filename: str
    extension: str
    size_bytes: int
    modified_at: str | None
    sha256: str | None
    category: str
    media_type: str | None
    status: str
    warnings: list[str]
    metadata: dict[str, Any]
    duplicate_of: str | None
    action: str
    suggested_associations: list[dict[str, Any]]
    associations: list[dict[str, Any]]
    integrity_status: str


class ProposedFact(ImportContract):
    key: str
    value: Any
    source_file_id: UUID | None
    origin: str
    conflict: bool
    decision: Literal["accept", "reject"] | None = None
    resolve_conflict: bool = False


class ImportDetail(ImportSummary):
    root_id: str | None
    relative_directory: str | None
    files: list[ImportedFileResponse]
    proposed_facts: list[ProposedFact]
    review: dict[str, Any]
    expected_context_revision: int


class ImportListResponse(ImportContract):
    items: list[ImportSummary]
    total: int
    limit: int
    offset: int


class ImportedFilesResponse(ImportContract):
    items: list[ImportedFileResponse]
    total: int
    limit: int
    offset: int


class ContextRevisionResponse(ImportContract):
    id: UUID
    import_id: UUID
    context_revision: int
    before_values: dict[str, Any]
    after_values: dict[str, Any]
    source_references: list[dict[str, Any]]
    created_at: datetime


class ImportOptions(ImportContract):
    roots: list[dict[str, str]]
    limits: dict[str, int | float]
