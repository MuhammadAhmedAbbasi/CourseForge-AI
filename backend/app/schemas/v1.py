"""Versioned contracts shared by the API, persistence layer, and future graph state."""

from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum
from pathlib import PurePosixPath
from typing import Annotated, Any, Literal, Self
from uuid import UUID, uuid4

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

NonEmpty = Annotated[str, Field(min_length=1, max_length=500)]
Position = Annotated[int, Field(ge=0, strict=True)]
Hours = Annotated[Decimal, Field(ge=0, max_digits=8, decimal_places=2, allow_inf_nan=False)]


class LifecycleStatus(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    COMPLETED = "completed"
    ARCHIVED = "archived"


class WorkStatus(StrEnum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    BLOCKED = "blocked"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class VerificationStatus(StrEnum):
    NOT_VERIFIED = "not_verified"
    PENDING = "pending"
    PASSED = "passed"
    FAILED = "failed"
    INCONCLUSIVE = "inconclusive"


class ApprovalStatus(StrEnum):
    NOT_REQUESTED = "not_requested"
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


class TeachingHoursRequirement(StrEnum):
    EXACT = "exact"
    MINIMUM = "minimum"
    PROPOSED = "proposed"
    UNSPECIFIED = "unspecified"


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)
    schema_version: Literal["1.0"] = "1.0"


class Entity(Contract):
    id: UUID = Field(default_factory=uuid4)
    revision: int = Field(default=1, ge=1, strict=True)
    created_at: AwareDatetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: AwareDatetime = Field(default_factory=lambda: datetime.now(UTC))

    @model_validator(mode="after")
    def chronological_metadata(self) -> Self:
        if self.updated_at < self.created_at:
            raise ValueError("updated_at cannot precede created_at")
        return self


class TitledEntity(Entity):
    title_zh: NonEmpty
    title_en: NonEmpty | None = None

    @field_validator("title_zh", "title_en")
    @classmethod
    def preserve_title(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("Title cannot be blank")
        # Do not strip, transliterate, normalize, or translate the original value.
        return value


class Course(TitledEntity):
    status: LifecycleStatus = LifecycleStatus.DRAFT
    description: str | None = Field(default=None, max_length=10000)
    positioning: str | None = Field(default=None, max_length=10000)
    learning_objectives: list[NonEmpty] = Field(default_factory=list)
    final_deliverable: str | None = Field(default=None, max_length=10000)
    original_outline: str | None = Field(default=None, max_length=50000)
    total_teaching_hours: Hours | None = None
    practical_teaching_hours: Hours | None = None
    total_teaching_hours_requirement: TeachingHoursRequirement = (
        TeachingHoursRequirement.UNSPECIFIED
    )
    practical_teaching_hours_requirement: TeachingHoursRequirement = (
        TeachingHoursRequirement.UNSPECIFIED
    )
    # Legacy shared qualifier retained for existing CF-002 contract consumers.
    teaching_hours_requirement: TeachingHoursRequirement = TeachingHoursRequirement.UNSPECIFIED
    # Kept for CF-001 wire compatibility. New clients should use total_teaching_hours.
    teaching_hours: Hours | None = None

    @model_validator(mode="before")
    @classmethod
    def map_legacy_teaching_hours(cls, value: Any) -> Any:
        if isinstance(value, dict):
            value = dict(value)
            shared = value.get("teaching_hours_requirement")
            for field in (
                "total_teaching_hours_requirement",
                "practical_teaching_hours_requirement",
            ):
                if field not in value and shared is not None:
                    value[field] = shared
            legacy = value.get("teaching_hours")
            total = value.get("total_teaching_hours")
            if total is None and legacy is not None:
                value["total_teaching_hours"] = legacy
            elif total is not None and legacy is not None and total != legacy:
                raise ValueError("teaching_hours and total_teaching_hours must match")
        return value

    @model_validator(mode="after")
    def exact_hour_consistency(self) -> Self:
        if (
            self.total_teaching_hours is not None
            and self.practical_teaching_hours is not None
            and self.total_teaching_hours_requirement == TeachingHoursRequirement.EXACT
            and self.practical_teaching_hours_requirement == TeachingHoursRequirement.EXACT
            and self.practical_teaching_hours > self.total_teaching_hours
        ):
            raise ValueError("Exact practical teaching hours cannot exceed exact total hours")
        return self


class Project(TitledEntity):
    course_id: UUID
    position: Position
    status: LifecycleStatus = LifecycleStatus.DRAFT
    description: str | None = Field(default=None, max_length=10000)
    learning_objectives: list[NonEmpty] = Field(default_factory=list)
    teaching_hours: Hours | None = None


class Task(TitledEntity):
    project_id: UUID
    position: Position
    description: str | None = Field(default=None, max_length=10000)
    status: WorkStatus = WorkStatus.PENDING
    teaching_hours: Hours | None = None
    verification_status: VerificationStatus = VerificationStatus.NOT_VERIFIED
    approval_status: ApprovalStatus = ApprovalStatus.NOT_REQUESTED
    artifact_refs: list["ArtifactReference"] = Field(default_factory=list)


class Agent(Entity):
    name: NonEmpty
    role: NonEmpty
    status: Literal["configured", "disabled", "archived"] = "configured"
    provider_key: NonEmpty | None = None
    # Capability names describe intent and confer no runtime permissions.
    capabilities: list[NonEmpty] = Field(default_factory=list)


class AgentAssignment(Entity):
    course_id: UUID
    task_id: UUID
    agent_id: UUID
    status: WorkStatus = WorkStatus.PENDING
    approval_status: ApprovalStatus = ApprovalStatus.NOT_REQUESTED


class ArtifactReference(Contract):
    artifact_id: UUID
    version: int = Field(ge=1, strict=True)


class Artifact(Entity):
    course_id: UUID
    task_id: UUID | None = None
    version: int = Field(default=1, ge=1, strict=True)
    supersedes_id: UUID | None = None
    storage_key: str = Field(min_length=1, max_length=1024)
    media_type: NonEmpty
    size_bytes: int | None = Field(default=None, ge=0, strict=True)
    sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    created_by_assignment_id: UUID | None = None
    source_refs: list[ArtifactReference] = Field(default_factory=list)
    status: Literal["registered", "available", "superseded", "deleted"] = "registered"
    verification_status: VerificationStatus = VerificationStatus.NOT_VERIFIED
    approval_status: ApprovalStatus = ApprovalStatus.NOT_REQUESTED

    @field_validator("storage_key")
    @classmethod
    def relative_storage_key(cls, value: str) -> str:
        path = PurePosixPath(value)
        if (
            path.is_absolute()
            or "\\" in value
            or ":" in value
            or any(part in {"", ".", ".."} for part in value.split("/"))
        ):
            raise ValueError("Storage key must be a relative POSIX path without traversal")
        return value


class TechnicalContext(Entity):
    course_id: UUID
    task_id: UUID | None = None
    technologies: list[NonEmpty] = Field(default_factory=list)
    constraints: list[NonEmpty] = Field(default_factory=list)
    source_refs: list[ArtifactReference] = Field(default_factory=list)


class CourseTechnicalContext(Entity):
    """Persistent, course-scoped context; large datasets and binaries remain external."""

    course_id: UUID
    technologies: list[NonEmpty] = Field(default_factory=list)
    datasets: list[NonEmpty] = Field(default_factory=list)
    models: list[NonEmpty] = Field(default_factory=list)
    hardware: list[NonEmpty] = Field(default_factory=list)
    constraints: list[NonEmpty] = Field(default_factory=list)
    approved_notes: str | None = Field(default=None, max_length=20000)


class PolicyReference(Entity):
    course_id: UUID
    name: NonEmpty
    policy_version: NonEmpty
    source_ref: ArtifactReference
    section: NonEmpty | None = None
    required: bool = True


class ExecutionEvidence(Entity):
    course_id: UUID
    task_id: UUID
    assignment_id: UUID | None = None
    status: VerificationStatus = VerificationStatus.NOT_VERIFIED
    environment_ref: ArtifactReference | None = None
    output_refs: list[ArtifactReference] = Field(default_factory=list)
    exit_code: int | None = Field(default=None, strict=True)
    started_at: AwareDatetime | None = None
    finished_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def execution_times(self) -> Self:
        if self.finished_at is not None and self.started_at is None:
            raise ValueError("finished_at requires started_at")
        if self.finished_at and self.started_at and self.finished_at < self.started_at:
            raise ValueError("finished_at cannot precede started_at")
        if self.status == VerificationStatus.PASSED and (
            self.exit_code != 0 or self.finished_at is None or not self.output_refs
        ):
            raise ValueError(
                "Passed execution requires exit code 0, completion, and output evidence"
            )
        return self


class EvaluationResult(Entity):
    course_id: UUID
    task_id: UUID
    status: VerificationStatus = VerificationStatus.NOT_VERIFIED
    rubric_ref: ArtifactReference
    artifact_refs: list[ArtifactReference] = Field(min_length=1)
    evidence_ids: list[UUID] = Field(default_factory=list)
    score: Decimal | None = Field(default=None, ge=0, le=1, allow_inf_nan=False)
    summary: str | None = Field(default=None, max_length=4000)


class ApprovalRequest(Entity):
    course_id: UUID
    task_id: UUID | None = None
    artifact_refs: list[ArtifactReference] = Field(min_length=1)
    requested_by: NonEmpty
    reason: str = Field(min_length=1, max_length=4000)
    status: ApprovalStatus = ApprovalStatus.PENDING
    decided_by: NonEmpty | None = None
    decided_at: AwareDatetime | None = None
    decision_note: str | None = Field(default=None, max_length=4000)

    @model_validator(mode="after")
    def decision_metadata(self) -> Self:
        decided = self.status in {ApprovalStatus.APPROVED, ApprovalStatus.REJECTED}
        if decided and (self.decided_by is None or self.decided_at is None):
            raise ValueError("Approval decisions require an actor and timestamp")
        if not decided and (self.decided_by is not None or self.decided_at is not None):
            raise ValueError("Only approved or rejected requests may contain decision metadata")
        if self.status == ApprovalStatus.NOT_REQUESTED:
            raise ValueError("An approval request must have been requested")
        if self.decided_at is not None and self.decided_at < self.created_at:
            raise ValueError("Decision cannot precede the request")
        return self


Task.model_rebuild()
