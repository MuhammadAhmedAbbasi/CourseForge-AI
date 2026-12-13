"""Contracts for source ingestion, deterministic parsing, and human review."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.api import CourseResponse
from app.schemas.v1 import TeachingHoursRequirement


class IngestionSourceType(StrEnum):
    PASTED_TEXT = "pasted_text"
    TEXT = "txt"
    MARKDOWN = "markdown"
    JSON = "json"
    DOCX = "docx"
    PDF = "pdf"


class IngestionStatus(StrEnum):
    UPLOADED = "uploaded"
    PARSED = "parsed"
    NEEDS_REVIEW = "needs_review"
    READY_FOR_CONFIRMATION = "ready_for_confirmation"
    CONFIRMED = "confirmed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class WarningSeverity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


class IngestionModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SourceReference(IngestionModel):
    line_start: int = Field(ge=1)
    line_end: int = Field(ge=1)
    excerpt: str = Field(max_length=500)


class ParsingWarning(IngestionModel):
    code: str = Field(min_length=1, max_length=80)
    message: str = Field(min_length=1, max_length=500)
    severity: WarningSeverity = WarningSeverity.WARNING
    source_references: list[SourceReference] = Field(default_factory=list)


HourValue = Annotated[Decimal, Field(ge=0, max_digits=8, decimal_places=2)]
TextValue = Annotated[str, Field(min_length=1, max_length=10000)]


class ParsedTask(IngestionModel):
    title_zh: str | None = Field(default=None, max_length=500)
    original_number: str | None = Field(default=None, max_length=40)
    position: int = Field(ge=0)
    description: str | None = Field(default=None, max_length=10000)
    teaching_hours: HourValue | None = None
    teaching_hours_proposed: bool = False
    requirements: list[TextValue] = Field(default_factory=list)
    source_references: list[SourceReference] = Field(default_factory=list)


class ParsedProject(IngestionModel):
    title_zh: str | None = Field(default=None, max_length=500)
    original_number: str | None = Field(default=None, max_length=40)
    position: int = Field(ge=0)
    description: str | None = Field(default=None, max_length=10000)
    objectives: list[TextValue] = Field(default_factory=list)
    teaching_hours: HourValue | None = None
    teaching_hours_proposed: bool = False
    tasks: list[ParsedTask] = Field(default_factory=list)
    source_references: list[SourceReference] = Field(default_factory=list)


class ParsedCourse(IngestionModel):
    title_zh: str | None = Field(default=None, max_length=500)
    title_en: str | None = Field(default=None, max_length=500)
    description: str | None = Field(default=None, max_length=10000)
    positioning: str | None = Field(default=None, max_length=10000)
    industry_relevance: str | None = Field(default=None, max_length=10000)
    target_roles: list[TextValue] = Field(default_factory=list)
    learning_objectives: list[TextValue] = Field(default_factory=list)
    design_methodology: str | None = Field(default=None, max_length=10000)
    total_teaching_hours: HourValue | None = None
    total_teaching_hours_requirement: TeachingHoursRequirement = (
        TeachingHoursRequirement.UNSPECIFIED
    )
    practical_teaching_hours: HourValue | None = None
    practical_teaching_hours_requirement: TeachingHoursRequirement = (
        TeachingHoursRequirement.UNSPECIFIED
    )
    proposed_total_teaching_hours: HourValue | None = None
    proposed_practical_teaching_hours: HourValue | None = None
    required_technologies: list[TextValue] = Field(default_factory=list)
    required_hardware: list[TextValue] = Field(default_factory=list)
    datasets: list[TextValue] = Field(default_factory=list)
    final_deliverable: str | None = Field(default=None, max_length=10000)
    supporting_deliverables: list[TextValue] = Field(default_factory=list)
    projects: list[ParsedProject] = Field(default_factory=list)
    unrecognized_content: list[str] = Field(default_factory=list)
    source_references: list[SourceReference] = Field(default_factory=list)


class PastedTextRequest(IngestionModel):
    text: str = Field(min_length=1, max_length=1_000_000)


class CurriculumReview(IngestionModel):
    expected_revision: int = Field(ge=1, strict=True)
    curriculum: ParsedCourse


class IngestionConfirmation(IngestionModel):
    expected_revision: int = Field(ge=1, strict=True)


class IngestionSummary(IngestionModel):
    id: UUID
    revision: int
    created_at: datetime
    updated_at: datetime
    source_type: IngestionSourceType
    original_filename: str | None
    source_sha256: str
    parser_version: str
    status: IngestionStatus
    warnings: list[ParsingWarning]
    curriculum: ParsedCourse
    course_id: UUID | None


class IngestionDetail(IngestionSummary):
    source_text: str
    source_file_reference: str | None
    source_curriculum: ParsedCourse
    review_changes: list[ReviewChange]


class ReviewChange(IngestionModel):
    path: str = Field(min_length=1, max_length=500)
    source_value: Any
    reviewed_value: Any
    revision: int = Field(ge=1)


class IngestionListResponse(IngestionModel):
    items: list[IngestionSummary]
    total: int
    limit: int
    offset: int


class IngestionConfirmationResponse(IngestionModel):
    ingestion: IngestionSummary
    course: CourseResponse
    already_confirmed: bool = False


class ParsedJSONEnvelope(IngestionModel):
    """Optional envelope used by explicit structured JSON source documents."""

    schema_version: Literal["1.0"] = "1.0"
    course: ParsedCourse
