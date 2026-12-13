"""Transactional persistence and review workflow for offline course ingestions."""

from __future__ import annotations

import hashlib
import logging
from datetime import UTC, datetime
from pathlib import Path
from threading import BoundedSemaphore
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.ingestion.extractors import (
    MAX_EXTRACTED_CHARACTERS,
    MAX_SOURCE_BYTES,
    SourceExtractionError,
    extract_source_isolated,
)
from app.ingestion.parser import (
    PARSER_VERSION,
    parse_json_outline,
    parse_text_outline,
    validate_curriculum,
)
from app.ingestion.storage import IngestionSourceStore, SourceStorageError
from app.models import Course, CourseIngestion, CourseTechnicalContext, Project, Task
from app.schemas.ingestion import (
    CurriculumReview,
    IngestionDetail,
    IngestionListResponse,
    IngestionSourceType,
    IngestionStatus,
    IngestionSummary,
    ParsedCourse,
    ParsingWarning,
    PastedTextRequest,
    ReviewChange,
    WarningSeverity,
)
from app.services import Conflict, DomainError, ResourceNotFound

logger = logging.getLogger("courseforge.ingestion")


class SourceIntegrityError(DomainError):
    status_code = 409
    code = "source_integrity_error"


_EXTENSION_TYPES = {
    ".txt": IngestionSourceType.TEXT,
    ".md": IngestionSourceType.MARKDOWN,
    ".markdown": IngestionSourceType.MARKDOWN,
    ".json": IngestionSourceType.JSON,
    ".docx": IngestionSourceType.DOCX,
    ".pdf": IngestionSourceType.PDF,
}
_DYNAMIC_WARNING_CODES = {
    "missing_course_title",
    "missing_projects",
    "missing_project_title",
    "missing_task_title",
    "project_without_tasks",
    "duplicate_project_number",
    "duplicate_task_number",
    "project_number_missing",
    "task_number_missing",
    "orphan_task",
    "empty_outline",
    "unsupported_maximum_hours_qualifier",
    "project_position_mismatch",
    "task_position_mismatch",
    "inconsistent_official_hours",
    "unrecognized_content",
}


class IngestionService:
    def __init__(
        self,
        session: Session,
        settings: Settings,
        extraction_limiter: BoundedSemaphore | None = None,
    ):
        self.session = session
        self.store = IngestionSourceStore(settings.ingestion_root)
        self.settings = settings
        self.extraction_limiter = extraction_limiter or BoundedSemaphore(
            settings.ingestion_processing_concurrency
        )

    def create_text(self, request: PastedTextRequest) -> IngestionSummary:
        source_text = request.text
        source_hash = hashlib.sha256(source_text.encode("utf-8")).hexdigest()
        return self._create(
            ingestion_id=uuid4(),
            source_type=IngestionSourceType.PASTED_TEXT,
            original_filename=None,
            source_hash=source_hash,
            source_text=source_text,
            source_file_reference=None,
            parse_json=False,
        )

    def create_file(self, filename: str, payload: bytes) -> IngestionSummary:
        if len(payload) > MAX_SOURCE_BYTES:
            raise DomainError("The source file exceeds the 5 MiB limit.")
        safe_name = _safe_filename(filename)
        suffix = Path(safe_name).suffix.lower()
        source_type = _EXTENSION_TYPES.get(suffix)
        if source_type is None:
            raise DomainError("Supported files are TXT, Markdown, JSON, DOCX, and text-based PDF.")
        ingestion_id = uuid4()
        try:
            file_reference = self.store.write(ingestion_id, suffix, payload)
        except SourceStorageError as exc:
            logger.error("source_storage_write_failed", extra={"ingestion_id": str(ingestion_id)})
            raise DomainError("The source file could not be stored locally.") from exc
        source_hash = hashlib.sha256(payload).hexdigest()
        try:
            extracted = extract_source_isolated(
                source_type,
                payload,
                timeout_seconds=self.settings.ingestion_processing_timeout_seconds,
                memory_limit_mb=self.settings.ingestion_processing_memory_mb,
                concurrency_limiter=self.extraction_limiter,
            )
            source_text = extracted.text
            summary = self._create(
                ingestion_id=ingestion_id,
                source_type=source_type,
                original_filename=safe_name,
                source_hash=source_hash,
                source_text=source_text,
                source_file_reference=file_reference,
                parse_json=source_type == IngestionSourceType.JSON,
            )
        except SourceExtractionError as exc:
            summary = self._create_failed(
                ingestion_id=ingestion_id,
                source_type=source_type,
                original_filename=safe_name,
                source_hash=source_hash,
                source_file_reference=file_reference,
                warning=ParsingWarning(
                    code=exc.code, message=exc.message, severity=WarningSeverity.ERROR
                ),
            )
        except Exception:
            try:
                self.store.delete(file_reference)
            except SourceStorageError:
                logger.error(
                    "source_storage_cleanup_failed", extra={"ingestion_id": str(ingestion_id)}
                )
            raise
        return summary

    def list(self, limit: int = 25, offset: int = 0) -> IngestionListResponse:
        total = self.session.scalar(select(func.count()).select_from(CourseIngestion)) or 0
        rows = self.session.scalars(
            select(CourseIngestion)
            .order_by(CourseIngestion.created_at.desc(), CourseIngestion.id)
            .limit(limit)
            .offset(offset)
        ).all()
        return IngestionListResponse(
            items=[self._summary(row) for row in rows], total=total, limit=limit, offset=offset
        )

    def get(self, ingestion_id: UUID) -> IngestionDetail:
        record = self._get(ingestion_id)
        return IngestionDetail(
            **self._summary(record).model_dump(),
            source_text=record.source_text,
            source_file_reference=record.source_file_reference,
            source_curriculum=record.source_curriculum,
            review_changes=record.review_changes,
        )

    def update_review(self, ingestion_id: UUID, request: CurriculumReview) -> IngestionDetail:
        try:
            with self.session.begin():
                record = self._get(ingestion_id, for_update=True)
                if record.status in {
                    IngestionStatus.CONFIRMED.value,
                    IngestionStatus.CANCELLED.value,
                    IngestionStatus.FAILED.value,
                }:
                    raise Conflict(
                        "This ingestion cannot be edited; use a new source for "
                        "failed or completed records"
                    )
                _expected_revision(record, request.expected_revision)
                curriculum = request.curriculum.model_copy(deep=True)
                source_curriculum = ParsedCourse.model_validate(record.source_curriculum)
                _retain_only_source_references(curriculum, source_curriculum)
                changes = _build_review_changes(source_curriculum, curriculum, record.revision + 1)
                static_warnings = [
                    item
                    for item in (ParsingWarning.model_validate(raw) for raw in record.warnings)
                    if item.code not in _DYNAMIC_WARNING_CODES
                ]
                warnings = static_warnings + validate_curriculum(curriculum)
                record.curriculum = curriculum.model_dump(mode="json")
                record.review_changes = [item.model_dump(mode="json") for item in changes]
                record.warnings = [warning.model_dump(mode="json") for warning in warnings]
                record.status = (
                    IngestionStatus.READY_FOR_CONFIRMATION.value
                    if not any(w.severity == WarningSeverity.ERROR for w in warnings)
                    else IngestionStatus.NEEDS_REVIEW.value
                )
                _touch(record)
            return self.get(ingestion_id)
        except Conflict:
            raise

    def confirm(
        self, ingestion_id: UUID, expected_revision: int
    ) -> tuple[CourseIngestion, Course, bool]:
        with self.session.begin():
            record = self._get(ingestion_id, for_update=True)
            if record.status == IngestionStatus.CONFIRMED.value and record.course_id:
                course = self.session.get(Course, record.course_id)
                if course is None:
                    raise Conflict("The previously confirmed course is unavailable")
                return record, course, True
            if record.status == IngestionStatus.CANCELLED.value:
                raise Conflict("Cancelled ingestions cannot be confirmed")
            _expected_revision(record, expected_revision)
            curriculum = ParsedCourse.model_validate(record.curriculum)
            warnings = validate_curriculum(curriculum)
            if any(warning.severity == WarningSeverity.ERROR for warning in warnings):
                raise Conflict("Resolve structural errors before confirming this curriculum")
            if record.status != IngestionStatus.READY_FOR_CONFIRMATION.value:
                raise Conflict("Review and save the curriculum before confirming it")
            course = Course(
                title_zh=curriculum.title_zh,
                title_en=curriculum.title_en,
                description=curriculum.description,
                positioning=curriculum.positioning,
                learning_objectives=list(curriculum.learning_objectives),
                final_deliverable=curriculum.final_deliverable,
                original_outline=record.source_text,
                total_teaching_hours=curriculum.total_teaching_hours,
                practical_teaching_hours=curriculum.practical_teaching_hours,
                total_teaching_hours_requirement=curriculum.total_teaching_hours_requirement.value,
                practical_teaching_hours_requirement=curriculum.practical_teaching_hours_requirement.value,
            )
            self.session.add(course)
            self.session.flush()
            context_notes = []
            if curriculum.industry_relevance:
                context_notes.append(f"Industry relevance: {curriculum.industry_relevance}")
            if curriculum.target_roles:
                context_notes.append(f"Target roles: {'; '.join(curriculum.target_roles)}")
            if curriculum.design_methodology:
                context_notes.append(f"Design methodology: {curriculum.design_methodology}")
            if curriculum.supporting_deliverables:
                context_notes.append(
                    f"Supporting deliverables: {'; '.join(curriculum.supporting_deliverables)}"
                )
            if curriculum.unrecognized_content:
                context_notes.append("Unmapped source content is retained in the ingestion record.")
            self.session.add(
                CourseTechnicalContext(
                    course_id=course.id,
                    technologies=list(curriculum.required_technologies),
                    datasets=list(curriculum.datasets),
                    hardware=list(curriculum.required_hardware),
                    constraints=context_notes,
                )
            )
            for parsed_project in curriculum.projects:
                project = Project(
                    course_id=course.id,
                    title_zh=parsed_project.title_zh,
                    description=parsed_project.description,
                    learning_objectives=list(parsed_project.objectives),
                    position=parsed_project.position,
                    teaching_hours=(
                        None
                        if parsed_project.teaching_hours_proposed
                        else parsed_project.teaching_hours
                    ),
                )
                self.session.add(project)
                self.session.flush()
                for parsed_task in parsed_project.tasks:
                    description = parsed_task.description
                    if parsed_task.requirements:
                        requirement_text = "Requirements:\n" + "\n".join(
                            f"- {requirement}" for requirement in parsed_task.requirements
                        )
                        description = (
                            f"{description}\n\n{requirement_text}"
                            if description
                            else requirement_text
                        )
                    self.session.add(
                        Task(
                            project_id=project.id,
                            title_zh=parsed_task.title_zh,
                            description=description,
                            position=parsed_task.position,
                            teaching_hours=(
                                None
                                if parsed_task.teaching_hours_proposed
                                else parsed_task.teaching_hours
                            ),
                        )
                    )
            self.session.flush()
            record.course_id = course.id
            record.status = IngestionStatus.CONFIRMED.value
            _touch(record)
        self.session.refresh(record)
        self.session.refresh(course)
        return record, course, False

    def cancel(self, ingestion_id: UUID, expected_revision: int) -> IngestionDetail:
        with self.session.begin():
            record = self._get(ingestion_id, for_update=True)
            if record.status == IngestionStatus.CONFIRMED.value:
                raise Conflict("Confirmed ingestions cannot be cancelled")
            if record.status != IngestionStatus.CANCELLED.value:
                _expected_revision(record, expected_revision)
                record.status = IngestionStatus.CANCELLED.value
                _touch(record)
        return self.get(ingestion_id)

    def read_source_file(self, ingestion_id: UUID) -> bytes:
        record = self._get(ingestion_id)
        try:
            if record.source_file_reference:
                source = self.store.read(record.source_file_reference)
            else:
                source = record.source_text.encode("utf-8")
        except (OSError, SourceStorageError) as exc:
            logger.error("source_storage_read_failed", extra={"ingestion_id": str(ingestion_id)})
            raise DomainError("The original source file is unavailable.") from exc
        if hashlib.sha256(source).hexdigest() != record.source_sha256:
            logger.error("source_integrity_mismatch", extra={"ingestion_id": str(ingestion_id)})
            raise SourceIntegrityError("The original source failed its integrity check.")
        return source

    def _create(
        self,
        *,
        ingestion_id: UUID,
        source_type: IngestionSourceType,
        original_filename: str | None,
        source_hash: str,
        source_text: str,
        source_file_reference: str | None,
        parse_json: bool,
    ) -> IngestionSummary:
        if len(source_text) > MAX_EXTRACTED_CHARACTERS:
            raise DomainError("Source text exceeds the 1,000,000 character limit.")
        try:
            curriculum, warnings = (
                parse_json_outline(source_text) if parse_json else parse_text_outline(source_text)
            )
            status = IngestionStatus.NEEDS_REVIEW
        except SourceExtractionError as exc:
            return self._create_failed(
                ingestion_id=ingestion_id,
                source_type=source_type,
                original_filename=original_filename,
                source_hash=source_hash,
                source_file_reference=source_file_reference,
                source_text=source_text,
                warning=ParsingWarning(
                    code=exc.code, message=exc.message, severity=WarningSeverity.ERROR
                ),
            )
        except Exception:
            logger.error("curriculum_parser_failed", extra={"ingestion_id": str(ingestion_id)})
            return self._create_failed(
                ingestion_id=ingestion_id,
                source_type=source_type,
                original_filename=original_filename,
                source_hash=source_hash,
                source_file_reference=source_file_reference,
                source_text=source_text,
                warning=ParsingWarning(
                    code="parser_failed",
                    message=(
                        "The source could not be parsed. Its original text remains "
                        "available for review."
                    ),
                    severity=WarningSeverity.ERROR,
                ),
            )
        record = CourseIngestion(
            id=ingestion_id,
            source_type=source_type.value,
            original_filename=original_filename,
            source_sha256=source_hash,
            source_text=source_text,
            source_file_reference=source_file_reference,
            parser_version=PARSER_VERSION,
            curriculum=curriculum.model_dump(mode="json"),
            source_curriculum=curriculum.model_dump(mode="json"),
            review_changes=[],
            warnings=[warning.model_dump(mode="json") for warning in warnings],
            status=status.value,
        )
        self._save(record, source_file_reference)
        return self._summary(record)

    def _create_failed(
        self,
        *,
        ingestion_id: UUID,
        source_type: IngestionSourceType,
        original_filename: str | None,
        source_hash: str,
        source_file_reference: str | None,
        warning: ParsingWarning,
        source_text: str = "",
    ) -> IngestionSummary:
        record = CourseIngestion(
            id=ingestion_id,
            source_type=source_type.value,
            original_filename=original_filename,
            source_sha256=source_hash,
            source_text=source_text,
            source_file_reference=source_file_reference,
            parser_version=PARSER_VERSION,
            curriculum=ParsedCourse().model_dump(mode="json"),
            source_curriculum=ParsedCourse().model_dump(mode="json"),
            review_changes=[],
            warnings=[warning.model_dump(mode="json")],
            status=IngestionStatus.FAILED.value,
        )
        self._save(record, source_file_reference)
        return self._summary(record)

    def _save(self, record: CourseIngestion, source_file_reference: str | None) -> None:
        try:
            with self.session.begin():
                self.session.add(record)
                self.session.flush()
        except Exception:
            if source_file_reference:
                try:
                    self.store.delete(source_file_reference)
                except SourceStorageError:
                    logger.error(
                        "source_storage_cleanup_failed", extra={"ingestion_id": str(record.id)}
                    )
            raise

    def _get(self, ingestion_id: UUID, *, for_update: bool = False) -> CourseIngestion:
        query = select(CourseIngestion).where(CourseIngestion.id == ingestion_id)
        if for_update:
            query = query.with_for_update(of=CourseIngestion)
        record = self.session.scalar(query)
        if record is None:
            raise ResourceNotFound("Ingestion was not found")
        return record

    def _summary(self, record: CourseIngestion) -> IngestionSummary:
        return IngestionSummary(
            id=record.id,
            revision=record.revision,
            created_at=record.created_at,
            updated_at=record.updated_at,
            source_type=record.source_type,
            original_filename=record.original_filename,
            source_sha256=record.source_sha256,
            parser_version=record.parser_version,
            status=record.status,
            warnings=record.warnings,
            curriculum=record.curriculum,
            course_id=record.course_id,
        )


def _safe_filename(filename: str) -> str:
    if not filename or len(filename) > 1024 or any(ord(char) < 32 for char in filename):
        raise DomainError("The uploaded filename is invalid.")
    basename = filename.replace("\\", "/").rsplit("/", 1)[-1].strip()
    if not basename or basename in {".", ".."} or len(basename) > 255:
        raise DomainError("The uploaded filename is invalid.")
    return basename


def _expected_revision(record: CourseIngestion, expected_revision: int) -> None:
    if record.revision != expected_revision:
        raise Conflict(
            f"Revision conflict: expected revision {expected_revision}, "
            f"current revision {record.revision}"
        )


def _touch(record: CourseIngestion) -> None:
    record.revision += 1
    record.updated_at = datetime.now(UTC)


def _retain_only_source_references(reviewed: ParsedCourse, source: ParsedCourse) -> None:
    allowed = {
        (reference.line_start, reference.line_end, reference.excerpt)
        for reference in _all_source_references(source)
    }
    _filter_model_references(reviewed, allowed)


def _all_source_references(course: ParsedCourse):
    yield from course.source_references
    for project in course.projects:
        yield from project.source_references
        for task in project.tasks:
            yield from task.source_references


def _filter_model_references(course: ParsedCourse, allowed: set[tuple[int, int, str]]) -> None:
    def retain(items):
        return [item for item in items if (item.line_start, item.line_end, item.excerpt) in allowed]

    course.source_references = retain(course.source_references)
    for project in course.projects:
        project.source_references = retain(project.source_references)
        for task in project.tasks:
            task.source_references = retain(task.source_references)


def _build_review_changes(
    source: ParsedCourse, reviewed: ParsedCourse, revision: int
) -> list[ReviewChange]:
    original = source.model_dump(mode="json")
    current = reviewed.model_dump(mode="json")
    changes: list[ReviewChange] = []

    def walk(before, after, path: str) -> None:
        if len(changes) >= 2000:
            return
        if isinstance(before, dict) and isinstance(after, dict):
            for key in sorted(set(before) | set(after)):
                if key == "source_references":
                    continue
                child_path = f"{path}/{key}"
                walk(before.get(key), after.get(key), child_path)
            return
        if isinstance(before, list) and isinstance(after, list):
            for index in range(max(len(before), len(after))):
                left = before[index] if index < len(before) else None
                right = after[index] if index < len(after) else None
                walk(left, right, f"{path}/{index}")
            return
        if before != after:
            changes.append(
                ReviewChange(
                    path=path or "/",
                    source_value=before,
                    reviewed_value=after,
                    revision=revision,
                )
            )

    walk(original, current, "")
    return changes
