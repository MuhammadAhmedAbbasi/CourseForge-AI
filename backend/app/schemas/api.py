"""HTTP request and response schemas for persistent course management."""

from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from app.schemas.v1 import (
    ApprovalStatus,
    LifecycleStatus,
    NonEmpty,
    TeachingHoursRequirement,
    VerificationStatus,
    WorkStatus,
)


def _official_title(value: str) -> str:
    if not value.strip():
        raise ValueError("Title cannot be blank")
    return value


OfficialTitle = Annotated[str, Field(min_length=1, max_length=500), AfterValidator(_official_title)]


def _normalize_hours(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


HoursInput = Annotated[
    Decimal,
    Field(ge=0, max_digits=8, decimal_places=2),
    AfterValidator(_normalize_hours),
]


def _reject_explicit_null(model: BaseModel, fields: set[str]) -> None:
    invalid = [field for field in fields & model.model_fields_set if getattr(model, field) is None]
    if invalid:
        raise ValueError(f"Fields cannot be null: {', '.join(sorted(invalid))}")


class APIModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class APIResponseModel(APIModel):
    schema_version: Literal["1.0"] = "1.0"


class CourseCreate(APIModel):
    title_zh: OfficialTitle
    title_en: OfficialTitle | None = None
    description: str | None = Field(default=None, max_length=10000)
    positioning: str | None = Field(default=None, max_length=10000)
    learning_objectives: list[NonEmpty] = Field(default_factory=list)
    final_deliverable: str | None = Field(default=None, max_length=10000)
    original_outline: str | None = Field(default=None, max_length=50000)
    total_teaching_hours: HoursInput | None = None
    practical_teaching_hours: HoursInput | None = None
    total_teaching_hours_requirement: TeachingHoursRequirement = (
        TeachingHoursRequirement.UNSPECIFIED
    )
    practical_teaching_hours_requirement: TeachingHoursRequirement = (
        TeachingHoursRequirement.UNSPECIFIED
    )
    teaching_hours_requirement: TeachingHoursRequirement | None = None

    @model_validator(mode="after")
    def compatible_legacy_qualifier(self) -> Self:
        if self.teaching_hours_requirement is not None:
            for field in (
                "total_teaching_hours_requirement",
                "practical_teaching_hours_requirement",
            ):
                if (
                    field in self.model_fields_set
                    and getattr(self, field) != self.teaching_hours_requirement
                ):
                    raise ValueError("Legacy and independent teaching-hour qualifiers conflict")
        total_qualifier = (
            self.total_teaching_hours_requirement
            if "total_teaching_hours_requirement" in self.model_fields_set
            else self.teaching_hours_requirement or self.total_teaching_hours_requirement
        )
        practical_qualifier = (
            self.practical_teaching_hours_requirement
            if "practical_teaching_hours_requirement" in self.model_fields_set
            else self.teaching_hours_requirement or self.practical_teaching_hours_requirement
        )
        if (
            self.total_teaching_hours is not None
            and self.practical_teaching_hours is not None
            and total_qualifier == TeachingHoursRequirement.EXACT
            and practical_qualifier
            in {TeachingHoursRequirement.EXACT, TeachingHoursRequirement.MINIMUM}
            and self.practical_teaching_hours > self.total_teaching_hours
        ):
            raise ValueError("Official practical hours cannot exceed an exact total-hours limit")
        return self


class CourseUpdate(APIModel):
    expected_revision: int = Field(ge=1, strict=True)
    title_zh: OfficialTitle | None = None
    title_en: OfficialTitle | None = None
    description: str | None = Field(default=None, max_length=10000)
    positioning: str | None = Field(default=None, max_length=10000)
    learning_objectives: list[NonEmpty] | None = None
    final_deliverable: str | None = Field(default=None, max_length=10000)
    original_outline: str | None = Field(default=None, max_length=50000)
    total_teaching_hours: HoursInput | None = None
    practical_teaching_hours: HoursInput | None = None
    total_teaching_hours_requirement: TeachingHoursRequirement | None = None
    practical_teaching_hours_requirement: TeachingHoursRequirement | None = None
    teaching_hours_requirement: TeachingHoursRequirement | None = None
    status: LifecycleStatus | None = None

    @model_validator(mode="after")
    def has_change(self) -> Self:
        _reject_explicit_null(
            self,
            {
                "title_zh",
                "learning_objectives",
                "total_teaching_hours_requirement",
                "practical_teaching_hours_requirement",
                "teaching_hours_requirement",
                "status",
            },
        )
        if self.teaching_hours_requirement is not None:
            for field in (
                "total_teaching_hours_requirement",
                "practical_teaching_hours_requirement",
            ):
                value = getattr(self, field)
                if field in self.model_fields_set and value != self.teaching_hours_requirement:
                    raise ValueError("Legacy and independent teaching-hour qualifiers conflict")
        fields = self.model_fields_set
        total_hours = self.total_teaching_hours if "total_teaching_hours" in fields else None
        practical_hours = (
            self.practical_teaching_hours if "practical_teaching_hours" in fields else None
        )
        total_qualifier = self.total_teaching_hours_requirement
        practical_qualifier = self.practical_teaching_hours_requirement
        if "total_teaching_hours_requirement" not in fields and self.teaching_hours_requirement:
            total_qualifier = self.teaching_hours_requirement
        if "practical_teaching_hours_requirement" not in fields and self.teaching_hours_requirement:
            practical_qualifier = self.teaching_hours_requirement
        if (
            total_hours is not None
            and practical_hours is not None
            and total_qualifier == TeachingHoursRequirement.EXACT
            and practical_qualifier
            in {TeachingHoursRequirement.EXACT, TeachingHoursRequirement.MINIMUM}
            and practical_hours > total_hours
        ):
            raise ValueError("Official practical hours cannot exceed an exact total-hours limit")
        if not self.model_fields_set.intersection(
            {
                "title_zh",
                "title_en",
                "description",
                "positioning",
                "learning_objectives",
                "final_deliverable",
                "original_outline",
                "total_teaching_hours",
                "practical_teaching_hours",
                "total_teaching_hours_requirement",
                "practical_teaching_hours_requirement",
                "teaching_hours_requirement",
                "status",
            }
        ):
            raise ValueError("At least one course field must be supplied")
        return self


class ArchiveRequest(APIModel):
    expected_revision: int = Field(ge=1, strict=True)


class ProjectCreate(APIModel):
    title_zh: OfficialTitle
    title_en: OfficialTitle | None = None
    description: str | None = Field(default=None, max_length=10000)
    learning_objectives: list[NonEmpty] = Field(default_factory=list)
    position: int | None = Field(default=None, ge=0, strict=True)
    teaching_hours: HoursInput | None = None
    status: LifecycleStatus = LifecycleStatus.DRAFT


class ProjectUpdate(APIModel):
    expected_revision: int = Field(ge=1, strict=True)
    title_zh: OfficialTitle | None = None
    title_en: OfficialTitle | None = None
    description: str | None = Field(default=None, max_length=10000)
    learning_objectives: list[NonEmpty] | None = None
    position: int | None = Field(default=None, ge=0, strict=True)
    teaching_hours: HoursInput | None = None
    status: LifecycleStatus | None = None

    @model_validator(mode="after")
    def has_change(self) -> Self:
        _reject_explicit_null(self, {"title_zh", "learning_objectives", "position", "status"})
        if not self.model_fields_set.intersection(
            {
                "title_zh",
                "title_en",
                "description",
                "learning_objectives",
                "position",
                "teaching_hours",
                "status",
            }
        ):
            raise ValueError("At least one project field must be supplied")
        return self


class TaskCreate(APIModel):
    title_zh: OfficialTitle
    title_en: OfficialTitle | None = None
    description: str | None = Field(default=None, max_length=10000)
    position: int | None = Field(default=None, ge=0, strict=True)
    teaching_hours: HoursInput | None = None


class TaskUpdate(APIModel):
    expected_revision: int = Field(ge=1, strict=True)
    title_zh: OfficialTitle | None = None
    title_en: OfficialTitle | None = None
    description: str | None = Field(default=None, max_length=10000)
    position: int | None = Field(default=None, ge=0, strict=True)
    teaching_hours: HoursInput | None = None
    status: WorkStatus | None = None

    @model_validator(mode="after")
    def has_change(self) -> Self:
        _reject_explicit_null(self, {"title_zh", "position", "status"})
        if not self.model_fields_set.intersection(
            {
                "title_zh",
                "title_en",
                "description",
                "position",
                "teaching_hours",
                "status",
            }
        ):
            raise ValueError("At least one task field must be supplied")
        return self


class TechnicalContextUpdate(APIModel):
    expected_revision: int = Field(ge=1, strict=True)
    technologies: list[NonEmpty] = Field(default_factory=list)
    datasets: list[NonEmpty] = Field(default_factory=list)
    models: list[NonEmpty] = Field(default_factory=list)
    hardware: list[NonEmpty] = Field(default_factory=list)
    constraints: list[NonEmpty] = Field(default_factory=list)
    approved_notes: str | None = Field(default=None, max_length=20000)


class EntityResponse(APIResponseModel):
    id: UUID
    revision: int
    created_at: datetime
    updated_at: datetime


class TechnicalContextResponse(EntityResponse):
    course_id: UUID
    technologies: list[str]
    datasets: list[str]
    models: list[str]
    hardware: list[str]
    constraints: list[str]
    approved_notes: str | None


class TaskResponse(EntityResponse):
    project_id: UUID
    title_zh: str
    title_en: str | None
    description: str | None
    position: int
    teaching_hours: Decimal | None
    status: WorkStatus
    verification_status: VerificationStatus
    approval_status: ApprovalStatus


class ProjectResponse(EntityResponse):
    course_id: UUID
    title_zh: str
    title_en: str | None
    description: str | None
    learning_objectives: list[str]
    position: int
    teaching_hours: Decimal | None
    status: LifecycleStatus
    task_count: int = 0


class CurriculumProject(ProjectResponse):
    tasks: list[TaskResponse] = Field(default_factory=list)


class CourseResponse(EntityResponse):
    title_zh: str
    title_en: str | None
    description: str | None
    positioning: str | None
    learning_objectives: list[str]
    final_deliverable: str | None
    original_outline: str | None
    total_teaching_hours: Decimal | None
    practical_teaching_hours: Decimal | None
    total_teaching_hours_requirement: TeachingHoursRequirement
    practical_teaching_hours_requirement: TeachingHoursRequirement
    teaching_hours_requirement: TeachingHoursRequirement
    # Compatibility field retained for CF-001 clients.
    teaching_hours: Decimal | None
    status: LifecycleStatus
    project_count: int = 0
    task_count: int = 0


class CourseListResponse(APIResponseModel):
    items: list[CourseResponse]
    total: int
    limit: int
    offset: int


class CourseStatsResponse(APIResponseModel):
    active_courses: int
    non_archived_courses: int
    archived_courses: int
    projects: int
    tasks: int


class CurriculumResponse(APIResponseModel):
    course: CourseResponse
    projects: list[CurriculumProject]


class ReadyResponse(APIResponseModel):
    status: str
    database: str
    service: str = "courseforge-api"
