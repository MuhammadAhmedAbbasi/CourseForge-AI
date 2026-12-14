"""Transactional review and confirmation of imported course materials."""

from __future__ import annotations

import hashlib
import logging
import mimetypes
import re
from datetime import UTC, datetime
from functools import wraps
from pathlib import Path
from threading import BoundedSemaphore
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.importing.scanner import SafeScanError, ScanLimits, inspect_file, safe_path, scan_directory
from app.importing.storage import ImportStorageError, ImportStore
from app.models import (
    Course,
    CourseImport,
    CourseTechnicalContext,
    ImportedFile,
    ImportedFileAssociation,
    Project,
    Task,
    TechnicalContextRevision,
)
from app.schemas.imports import ImportCreate, ImportDetail, ImportReview
from app.services import Conflict, DomainError, ResourceNotFound

logger = logging.getLogger("courseforge.imports")
_CONTEXT_KEYS = {"technologies", "datasets", "models", "hardware", "constraints"}
_FACT_CONTEXT = {
    "dataset": "datasets",
    "datasets": "datasets",
    "data_dir": "datasets",
    "dataset_path": "datasets",
    "framework": "technologies",
    "frameworks": "technologies",
    "dependencies": "technologies",
    "imports": "technologies",
    "model": "models",
    "model_name": "models",
    "model_type": "models",
    "architecture": "models",
    "hardware": "hardware",
    "device": "hardware",
}
_SECRET_NAME = re.compile(
    r"(^|[._-])(\.env|credentials?|secrets?|id_rsa|id_ed25519|known_hosts)([._-]|$)", re.I
)
_SUGGESTION = re.compile(r"(?:^|[/_.-])p(?P<project>\d+)[/_ .-]*t(?P<task>\d+)(?:$|[/_.-])", re.I)


def _transactional(method):
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        self._transaction_managed_files = []
        self._after_commit = []
        try:
            try:
                with self.session.begin():
                    result = method(self, *args, **kwargs)
            except Exception:
                for reference in self._transaction_managed_files:
                    try:
                        self.store.delete_managed(reference)
                    except ImportStorageError:
                        logger.error("import_managed_rollback_cleanup_failed")
                raise
            for callback in self._after_commit:
                try:
                    callback()
                except ImportStorageError:
                    logger.error("import_staging_cleanup_failed")
            return result
        finally:
            self._transaction_managed_files = []
            self._after_commit = []

    return wrapped


def _expected(record, revision: int) -> None:
    if record.revision != revision:
        raise Conflict(
            f"Revision conflict: expected revision {revision}, current revision {record.revision}"
        )


def _touch(record) -> None:
    record.revision += 1
    record.updated_at = datetime.now(UTC)


class CourseImportService:
    def __init__(
        self,
        session: Session,
        settings: Settings,
        extraction_limiter: BoundedSemaphore | None = None,
        scan_limiter: BoundedSemaphore | None = None,
    ):
        self.session = session
        self.settings = settings
        self.store = ImportStore(settings.artifact_root / "course_imports")
        self.extraction_limiter = extraction_limiter or BoundedSemaphore(
            settings.ingestion_processing_concurrency
        )
        self.scan_limiter = scan_limiter or BoundedSemaphore(settings.ingestion_api_concurrency)
        self._transaction_managed_files: list[str] = []
        self._after_commit = []

    def options(self) -> dict:
        return {
            "roots": [
                {"id": f"root-{index}", "label": f"Approved local source {index + 1}"}
                for index, _ in enumerate(self.settings.import_roots)
            ],
            "limits": {
                "max_depth": self.settings.import_max_depth,
                "max_files": self.settings.import_max_files,
                "max_file_bytes": self.settings.import_max_file_bytes,
                "max_total_bytes": self.settings.import_max_total_bytes,
                "max_metadata_bytes": self.settings.import_max_metadata_bytes,
                "max_scan_seconds": self.settings.import_max_scan_seconds,
            },
        }

    @_transactional
    def create(self, course_id: UUID, request: ImportCreate) -> CourseImport:
        course = self.session.get(Course, course_id)
        if course is None:
            raise ResourceNotFound("Course not found")
        if course.status == "archived":
            raise Conflict("Archived courses cannot receive imported materials")
        if request.source_type == "local":
            self._root(request.root_id)
            if not request.relative_directory:
                raise DomainError("Choose a directory beneath the approved local source")
            relative = self._relative(request.relative_directory)
            root = self._root(request.root_id)
            path = safe_path(root, relative)
            if not path.is_dir():
                raise DomainError("The selected source directory is unavailable")
        elif request.root_id is not None or request.relative_directory is not None:
            raise DomainError("Uploaded imports do not accept local directory references")
        record = CourseImport(
            course_id=course_id,
            source_type=request.source_type,
            source_label=request.source_label.strip(),
            root_id=request.root_id,
            relative_directory=(
                self._relative(request.relative_directory) if request.relative_directory else None
            ),
            status="draft",
        )
        self.session.add(record)
        self.session.flush()
        return record

    @_transactional
    def upload(
        self,
        course_id: UUID,
        import_id: UUID,
        relative_path: str,
        payload: bytes,
        expected_revision: int,
    ) -> CourseImport:
        record = self._get(course_id, import_id, lock=True)
        if record.source_type != "uploads" or record.status != "draft":
            raise Conflict("Files can only be uploaded to an active upload draft")
        _expected(record, expected_revision)
        relative = self._relative(relative_path)
        uploads = (record.review or {}).get("uploads", [])
        if relative not in uploads and len(uploads) >= self.settings.import_max_files:
            raise DomainError("Import exceeds the configured file-count limit")
        staged_total = 0
        for existing in uploads:
            try:
                staged_total += (self.store.staging / import_id.hex / existing).stat().st_size
            except OSError:
                continue
        if (
            relative not in uploads
            and staged_total + len(payload) > self.settings.import_max_total_bytes
        ):
            raise DomainError("Import exceeds the configured total-byte limit")
        if _SECRET_NAME.search(Path(relative).name) or Path(relative).name.lower() in {
            ".env",
            "id_rsa",
            "id_ed25519",
        }:
            raise DomainError("Sensitive files are excluded from import")
        if len(payload) > self.settings.import_max_file_bytes:
            raise DomainError("File exceeds the configured import size limit")
        try:
            self.store.stage_bytes(import_id, relative, payload)
        except ImportStorageError as exc:
            raise DomainError(str(exc)) from exc
        record.review = {
            **(record.review or {}),
            "uploads": sorted(set((record.review or {}).get("uploads", []) + [relative])),
        }
        _touch(record)
        self.session.flush()
        return record

    @_transactional
    def scan(self, course_id: UUID, import_id: UUID, expected_revision: int) -> ImportDetail:
        if not self.scan_limiter.acquire(timeout=self.settings.import_max_scan_seconds):
            raise Conflict("Another import scan is using the available local capacity")
        try:
            return self._scan(course_id, import_id, expected_revision)
        finally:
            self.scan_limiter.release()

    def _scan(self, course_id: UUID, import_id: UUID, expected_revision: int) -> ImportDetail:
        record = self._get(course_id, import_id, lock=True)
        if record.status not in {"draft", "scanned"}:
            raise Conflict("This import cannot be scanned in its current state")
        _expected(record, expected_revision)
        limits = self._limits()
        if record.source_type == "local":
            root = self._root(record.root_id)
            results = scan_directory(
                root, record.relative_directory or "", limits, self.extraction_limiter
            )
            source_root_id = record.root_id
        else:
            results = []
            stage_root = self.store.staging / import_id.hex
            for relative in (record.review or {}).get("uploads", []):
                staged = safe_path(stage_root, relative)
                result = inspect_file(staged, relative, limits, self.extraction_limiter)
                results.append(result)
            source_root_id = None
        self.session.query(ImportedFile).filter(ImportedFile.import_id == import_id).delete()
        course = self.session.get(Course, course_id)
        suggestions = self._task_suggestions(course_id)
        by_hash: dict[str, str] = {}
        warnings: list[str] = []
        proposed_facts: list[dict] = []
        total = 0
        for item in results[: self.settings.import_max_files]:
            total += int(item["size_bytes"])
            if item.get("sha256") and item["sha256"] in by_hash:
                item["duplicate_of"] = by_hash[item["sha256"]]
            elif item.get("sha256"):
                by_hash[item["sha256"]] = item["relative_path"]
            suggested = self._suggest(item["relative_path"], suggestions)
            file_record = ImportedFile(
                id=uuid4(),
                import_id=import_id,
                course_id=course_id,
                relative_path=item["relative_path"],
                original_filename=item["original_filename"],
                extension=item["extension"],
                size_bytes=item["size_bytes"],
                modified_at=item["modified_at"],
                sha256=item.get("sha256"),
                category=item["category"],
                media_type=item.get("media_type")
                or mimetypes.guess_type(item["original_filename"])[0],
                scan_status=item["status"],
                warnings=item["warnings"],
                metadata_json=item["metadata"],
                duplicate_of=item.get("duplicate_of"),
                suggested_associations=suggested,
                action="skip"
                if item["status"] in {"skipped", "rejected"}
                else ("reference" if record.source_type == "local" else "managed"),
                external_root_id=source_root_id,
                external_relative_path=item["relative_path"]
                if record.source_type == "local"
                else None,
                integrity_status="not_imported",
            )
            self.session.add(file_record)
            for fact in item["metadata"].get("facts", []):
                value = fact.get("value")
                key = _FACT_CONTEXT.get(fact.get("key", ""))
                values = value if isinstance(value, list) else [value]
                if key and value is not None:
                    for candidate in values:
                        if (
                            not isinstance(candidate, str)
                            or not candidate.strip()
                            or len(candidate) > 500
                        ):
                            continue
                        conflict = candidate not in getattr(course.technical_context, key, [])
                        proposed_facts.append(
                            {
                                "key": key,
                                "value": candidate,
                                "source_file_id": str(file_record.id),
                                "origin": "extracted",
                                "conflict": conflict,
                            }
                        )
            warnings.extend(item["warnings"])
        record.file_count = len(results)
        record.total_bytes = total
        record.warnings = sorted(set(warnings))
        record.status = "scanned"
        record.scanned_at = datetime.now(UTC)
        record.review = {
            "uploads": (record.review or {}).get("uploads", []),
            "files": [],
            "facts": proposed_facts,
            "expected_context_revision": course.technical_context.revision
            if course.technical_context
            else 1,
        }
        _touch(record)
        self.session.flush()
        return self.detail(course_id, import_id)

    @_transactional
    def review(self, course_id: UUID, import_id: UUID, request: ImportReview) -> ImportDetail:
        record = self._get(course_id, import_id, lock=True)
        if record.status not in {"scanned", "reviewed"}:
            raise Conflict("Only a scanned draft can be reviewed")
        _expected(record, request.expected_revision)
        context = self.session.scalar(
            select(CourseTechnicalContext)
            .where(CourseTechnicalContext.course_id == course_id)
            .with_for_update()
        )
        context_revision = context.revision if context else 1
        if context_revision != request.expected_context_revision:
            raise Conflict(
                "Technical context changed: expected revision "
                f"{request.expected_context_revision}, current revision {context_revision}"
            )
        files = {
            file.id: file
            for file in self.session.scalars(
                select(ImportedFile).where(ImportedFile.import_id == import_id)
            ).all()
        }
        if {item.id for item in request.files} != set(files):
            raise DomainError("Review must include each scanned file exactly once")
        reviewed_file_data = []
        for item in request.files:
            file = files[item.id]
            if item.action == "managed" and (
                file.scan_status in {"skipped", "rejected"}
                or file.size_bytes > self.settings.import_max_file_bytes
            ):
                raise DomainError("This file cannot be copied into managed storage")
            if item.action == "reference" and file.scan_status in {"skipped", "rejected"}:
                raise DomainError("Skipped or rejected files cannot be referenced")
            if item.action == "reference" and record.source_type != "local":
                raise DomainError("External references require an approved local source")
            for association in item.associations:
                self._validate_association(
                    course_id, association.scope, association.project_id, association.task_id
                )
            file.action = item.action
            reviewed_file_data.append(
                {
                    "file_id": str(file.id),
                    "action": item.action,
                    "associations": [
                        association.model_dump(mode="json") for association in item.associations
                    ],
                }
            )
        facts_snapshot = (record.review or {}).get("facts", [])
        approved_facts = []
        for fact in request.facts:
            if fact.key not in _CONTEXT_KEYS:
                raise DomainError("This technical fact cannot update the structured course context")
            if not isinstance(fact.value, str) or not fact.value.strip() or len(fact.value) > 500:
                raise DomainError(
                    "Technical context values must be non-empty strings of at most 500 characters"
                )
            if fact.source_file_id is not None and fact.source_file_id not in files:
                raise DomainError("Technical fact references a file outside this import")
            known = [
                entry
                for entry in facts_snapshot
                if entry["key"] == fact.key
                and entry.get("value") == fact.value
                and entry.get("source_file_id") == str(fact.source_file_id)
            ]
            if fact.origin == "extracted" and not known:
                raise DomainError("Extracted technical facts must come from scanned file metadata")
            existing = getattr(context, fact.key, []) if context else []
            conflict = (
                fact.value not in existing if isinstance(existing, list) else existing != fact.value
            )
            if conflict and fact.decision == "accept" and not fact.resolve_conflict:
                raise Conflict("Conflicting technical information requires an explicit resolution")
            approved_facts.append({**fact.model_dump(mode="json"), "conflict": conflict})
        record.review = {
            "files": reviewed_file_data,
            "facts": approved_facts,
            "expected_context_revision": context_revision,
        }
        record.status = "reviewed"
        _touch(record)
        self.session.flush()
        return self.detail(course_id, import_id)

    @_transactional
    def confirm(self, course_id: UUID, import_id: UUID, expected_revision: int) -> ImportDetail:
        record = self._get(course_id, import_id, lock=True)
        if record.status == "confirmed":
            return self.detail(course_id, import_id)
        if record.status == "cancelled":
            raise Conflict("Cancelled imports cannot be confirmed")
        _expected(record, expected_revision)
        if record.status != "reviewed":
            raise Conflict("Save the current review before confirming the import")
        files = {
            file.id: file
            for file in self.session.scalars(
                select(ImportedFile).where(ImportedFile.import_id == import_id).with_for_update()
            ).all()
        }
        review_by_id = {
            UUID(item["file_id"]): item for item in (record.review or {}).get("files", [])
        }
        if set(review_by_id) != set(files):
            raise Conflict("The saved file review is incomplete")
        staged_promoted: list[str] = []
        context = self.session.scalar(
            select(CourseTechnicalContext)
            .where(CourseTechnicalContext.course_id == course_id)
            .with_for_update()
        )
        current_context_revision = context.revision if context else 1
        if current_context_revision != record.review.get("expected_context_revision"):
            raise Conflict(
                "Technical context changed after review; reload and review the import again"
            )
        before = self._context_values(context)
        associations_to_add = []
        try:
            for file_id, file in files.items():
                item = review_by_id[file_id]
                file.action = item["action"]
                if file.action == "managed":
                    if record.source_type == "uploads":
                        rel, digest = self.store.promote(import_id, file.relative_path)
                    else:
                        source = safe_path(
                            self._root(file.external_root_id), file.external_relative_path or ""
                        )
                        rel, digest = self._copy_local(import_id, source, file.relative_path)
                    if file.sha256 is None or digest != file.sha256:
                        self.store.delete_managed(rel)
                        raise Conflict("Imported source changed after scanning")
                    file.managed_reference = rel
                    file.storage_kind = "managed"
                    file.integrity_status = "verified"
                    staged_promoted.append(rel)
                    self._transaction_managed_files.append(rel)
                elif file.action == "reference":
                    if record.source_type != "local":
                        raise DomainError(
                            "External reference action is allowed only for configured local sources"
                        )
                    root = self._root(file.external_root_id)
                    source = safe_path(root, file.external_relative_path or "")
                    digest = self._hash_file(source)
                    if digest != file.sha256:
                        raise Conflict("Referenced source changed after scanning")
                    file.storage_kind = "external"
                    file.integrity_status = "verified"
                for assoc in item["associations"]:
                    associations_to_add.append((file, assoc))
            accepted = [
                fact for fact in record.review.get("facts", []) if fact["decision"] == "accept"
            ]
            context_values = self._context_values(context)
            if accepted and context is None:
                context = CourseTechnicalContext(course_id=course_id)
                self.session.add(context)
                self.session.flush()
                context_values = self._context_values(context)
                before = self._context_values(context)
            source_refs = []
            for fact in accepted:
                key, value = fact["key"], fact["value"]
                if value not in context_values[key]:
                    context_values[key].append(value)
                source_refs.append(
                    {
                        "fact": key,
                        "value": value,
                        "file_id": fact.get("source_file_id"),
                        "origin": fact["origin"],
                    }
                )
            if accepted:
                for key in _CONTEXT_KEYS:
                    setattr(context, key, context_values[key])
                context.revision += 1
                context.updated_at = datetime.now(UTC)
                self.session.add(
                    TechnicalContextRevision(
                        course_id=course_id,
                        import_id=import_id,
                        context_revision=context.revision,
                        before_values=before,
                        after_values=context_values,
                        source_references=source_refs,
                    )
                )
            for file, assoc in associations_to_add:
                self.session.add(
                    ImportedFileAssociation(
                        file_id=file.id,
                        course_id=course_id,
                        scope=assoc["scope"],
                        project_id=assoc.get("project_id"),
                        task_id=assoc.get("task_id"),
                    )
                )
            record.status = "confirmed"
            record.confirmed_at = datetime.now(UTC)
            _touch(record)
            self.session.flush()
        except Exception:
            for rel in staged_promoted:
                try:
                    self.store.delete_managed(rel)
                except ImportStorageError:
                    logger.error(
                        "import_managed_rollback_cleanup_failed",
                        extra={"import_id": str(import_id)},
                    )
            raise
        self._after_commit.append(lambda: self.store.cleanup_staging(import_id))
        return self.detail(course_id, import_id)

    @_transactional
    def cancel(self, course_id: UUID, import_id: UUID, expected_revision: int) -> ImportDetail:
        record = self._get(course_id, import_id, lock=True)
        if record.status in {"confirmed", "cancelled"}:
            raise Conflict("Completed imports cannot be cancelled")
        _expected(record, expected_revision)
        record.status = "cancelled"
        _touch(record)
        self.session.flush()
        self._after_commit.append(lambda: self.store.cleanup_staging(import_id))
        return self.detail(course_id, import_id)

    def detail(self, course_id: UUID, import_id: UUID) -> ImportDetail:
        record = self._get(course_id, import_id)
        files = self.session.scalars(
            select(ImportedFile)
            .where(ImportedFile.import_id == import_id)
            .order_by(ImportedFile.relative_path)
        ).all()
        associations = self.session.scalars(
            select(ImportedFileAssociation).where(ImportedFileAssociation.course_id == course_id)
        ).all()
        by_file: dict[UUID, list[dict]] = {}
        for assoc in associations:
            by_file.setdefault(assoc.file_id, []).append(
                {
                    "scope": assoc.scope,
                    "project_id": str(assoc.project_id) if assoc.project_id else None,
                    "task_id": str(assoc.task_id) if assoc.task_id else None,
                }
            )
        review_files = {
            UUID(item["file_id"]): item for item in (record.review or {}).get("files", [])
        }
        proposed = (record.review or {}).get("facts", [])
        return ImportDetail(
            id=record.id,
            course_id=record.course_id,
            revision=record.revision,
            source_type=record.source_type,
            source_label=record.source_label,
            status=record.status,
            file_count=record.file_count,
            total_bytes=record.total_bytes,
            warnings=record.warnings,
            scanned_at=record.scanned_at,
            confirmed_at=record.confirmed_at,
            root_id=record.root_id,
            relative_directory=record.relative_directory,
            files=[
                {
                    "id": file.id,
                    "relative_path": file.relative_path,
                    "original_filename": file.original_filename,
                    "extension": file.extension,
                    "size_bytes": file.size_bytes,
                    "modified_at": file.modified_at,
                    "sha256": file.sha256,
                    "category": file.category,
                    "media_type": file.media_type,
                    "status": file.scan_status,
                    "warnings": file.warnings,
                    "metadata": file.metadata_json,
                    "duplicate_of": file.duplicate_of,
                    "action": review_files.get(file.id, {}).get("action", file.action),
                    "suggested_associations": file.suggested_associations,
                    "associations": by_file.get(
                        file.id, review_files.get(file.id, {}).get("associations", [])
                    ),
                    "integrity_status": file.integrity_status,
                }
                for file in files
            ],
            proposed_facts=[
                {
                    "key": fact["key"],
                    "value": fact["value"],
                    "source_file_id": fact.get("source_file_id"),
                    "origin": fact.get("origin", "extracted"),
                    "conflict": fact.get("conflict", False),
                    "decision": fact.get("decision"),
                    "resolve_conflict": fact.get("resolve_conflict", False),
                }
                for fact in proposed
            ],
            review=record.review or {},
            expected_context_revision=(record.review or {}).get(
                "expected_context_revision", self._context_revision(course_id)
            ),
        )

    def list_imports(self, course_id: UUID, limit: int, offset: int) -> dict:
        self._course(course_id)
        total = (
            self.session.scalar(
                select(func.count())
                .select_from(CourseImport)
                .where(CourseImport.course_id == course_id)
            )
            or 0
        )
        rows = self.session.scalars(
            select(CourseImport)
            .where(CourseImport.course_id == course_id)
            .order_by(CourseImport.created_at.desc())
            .limit(limit)
            .offset(offset)
        ).all()
        return {
            "items": [self._summary(row) for row in rows],
            "total": total,
            "limit": limit,
            "offset": offset,
        }

    def imported_files(self, course_id: UUID, limit: int, offset: int) -> dict:
        self._course(course_id)
        query = (
            select(ImportedFile)
            .join(CourseImport, CourseImport.id == ImportedFile.import_id)
            .where(
                ImportedFile.course_id == course_id,
                CourseImport.status == "confirmed",
                ImportedFile.storage_kind.is_not(None),
            )
        )
        total = self.session.scalar(select(func.count()).select_from(query.subquery())) or 0
        rows = self.session.scalars(
            query.order_by(ImportedFile.created_at.desc()).limit(limit).offset(offset)
        ).all()
        return {
            "items": [self._file_response(row) for row in rows],
            "total": total,
            "limit": limit,
            "offset": offset,
        }

    @_transactional
    def verify_file(self, course_id: UUID, file_id: UUID) -> dict:
        file = self.session.scalar(
            select(ImportedFile)
            .where(ImportedFile.id == file_id, ImportedFile.course_id == course_id)
            .with_for_update()
        )
        if file is None:
            raise ResourceNotFound("Imported file not found")
        try:
            if file.storage_kind == "managed":
                path = self.store.read_managed(file.managed_reference or "")
            elif file.storage_kind == "external":
                path = safe_path(
                    self._root(file.external_root_id), file.external_relative_path or ""
                )
            else:
                raise Conflict("File was not confirmed into managed or external storage")
            digest = self._hash_file(path)
            file.integrity_status = "verified" if digest == file.sha256 else "integrity_error"
            if digest != file.sha256:
                logger.warning(
                    "import_file_integrity_mismatch",
                    extra={"course_id": str(course_id), "file_id": str(file_id)},
                )
                raise Conflict("Imported file integrity verification failed")
            return self._file_response(file)
        except (OSError, SafeScanError) as exc:
            file.integrity_status = "missing_or_unavailable"
            logger.warning(
                "import_file_unavailable",
                extra={"course_id": str(course_id), "file_id": str(file_id)},
            )
            raise ResourceNotFound("Imported file is unavailable") from exc

    def open_file(self, course_id: UUID, file_id: UUID):
        file = self.session.scalar(
            select(ImportedFile).where(
                ImportedFile.id == file_id, ImportedFile.course_id == course_id
            )
        )
        if file is None:
            raise ResourceNotFound("Imported file not found")
        try:
            if file.storage_kind == "managed":
                path = self.store.read_managed(file.managed_reference or "")
            elif file.storage_kind == "external":
                path = safe_path(
                    self._root(file.external_root_id), file.external_relative_path or ""
                )
            else:
                raise Conflict("File was not confirmed into managed or external storage")
            stream = path.open("rb")
            digest = hashlib.sha256()
            while chunk := stream.read(1024 * 1024):
                digest.update(chunk)
            if digest.hexdigest() != file.sha256:
                stream.close()
                logger.warning(
                    "import_file_integrity_mismatch",
                    extra={"course_id": str(course_id), "file_id": str(file_id)},
                )
                file.integrity_status = "integrity_error"
                raise Conflict("Imported file integrity verification failed")
            file.integrity_status = "verified"
            stream.seek(0)
            return stream, file.media_type or "application/octet-stream", file.original_filename
        except (OSError, SafeScanError) as exc:
            file.integrity_status = "missing_or_unavailable"
            logger.warning(
                "import_file_unavailable",
                extra={"course_id": str(course_id), "file_id": str(file_id)},
            )
            raise ResourceNotFound("Imported file is unavailable") from exc

    def context_revisions(self, course_id: UUID, limit: int, offset: int) -> dict:
        self._course(course_id)
        query = select(TechnicalContextRevision).where(
            TechnicalContextRevision.course_id == course_id
        )
        total = self.session.scalar(select(func.count()).select_from(query.subquery())) or 0
        rows = self.session.scalars(
            query.order_by(TechnicalContextRevision.created_at.desc()).limit(limit).offset(offset)
        ).all()
        return {
            "items": [
                {
                    "id": row.id,
                    "import_id": row.import_id,
                    "context_revision": row.context_revision,
                    "before_values": row.before_values,
                    "after_values": row.after_values,
                    "source_references": row.source_references,
                    "created_at": row.created_at,
                }
                for row in rows
            ],
            "total": total,
            "limit": limit,
            "offset": offset,
        }

    def _get(self, course_id: UUID, import_id: UUID, lock: bool = False) -> CourseImport:
        query = select(CourseImport).where(
            CourseImport.id == import_id, CourseImport.course_id == course_id
        )
        record = self.session.scalar(query.with_for_update() if lock else query)
        if record is None:
            raise ResourceNotFound("Course import not found")
        return record

    def _course(self, course_id: UUID) -> Course:
        course = self.session.get(Course, course_id)
        if course is None:
            raise ResourceNotFound("Course not found")
        return course

    def _root(self, root_id: str | None) -> Path:
        if not root_id or not root_id.startswith("root-") or not root_id[5:].isdigit():
            raise DomainError("Approved local source was not found")
        index = int(root_id[5:])
        if index >= len(self.settings.import_roots):
            raise DomainError("Approved local source was not found")
        return self.settings.import_roots[index]

    @staticmethod
    def _relative(value: str) -> str:
        value = value.replace("\\", "/")
        if (
            not value
            or value.startswith("/")
            or re.match(r"^[A-Za-z]:", value)
            or any(part in {"", ".", ".."} for part in value.split("/"))
        ):
            raise DomainError("Import path must be a safe relative path")
        return value

    def _limits(self) -> ScanLimits:
        return ScanLimits(
            max_depth=self.settings.import_max_depth,
            max_files=self.settings.import_max_files,
            max_copy_bytes=self.settings.import_max_file_bytes,
            max_total_bytes=self.settings.import_max_total_bytes,
            max_metadata_bytes=self.settings.import_max_metadata_bytes,
            max_duration_seconds=self.settings.import_max_scan_seconds,
            document_timeout_seconds=self.settings.ingestion_processing_timeout_seconds,
            document_memory_mb=self.settings.ingestion_processing_memory_mb,
        )

    def _task_suggestions(self, course_id: UUID) -> list[dict]:
        rows = self.session.execute(
            select(Project.id, Project.position, Task.id, Task.position)
            .join(Task, Task.project_id == Project.id)
            .where(Project.course_id == course_id)
        ).all()
        return [
            {
                "project_id": str(row[0]),
                "project_position": row[1],
                "task_id": str(row[2]),
                "task_position": row[3],
            }
            for row in rows
        ]

    @staticmethod
    def _suggest(path: str, candidates: list[dict]) -> list[dict]:
        match = _SUGGESTION.search(path)
        if not match:
            return []
        project_index, task_index = int(match.group("project")) - 1, int(match.group("task")) - 1
        found = next(
            (
                item
                for item in candidates
                if item["project_position"] == project_index and item["task_position"] == task_index
            ),
            None,
        )
        return (
            [
                {
                    "scope": "task",
                    "project_id": found["project_id"],
                    "task_id": found["task_id"],
                    "suggested": True,
                }
            ]
            if found
            else []
        )

    def _validate_association(
        self, course_id: UUID, scope: str, project_id: UUID | None, task_id: UUID | None
    ) -> None:
        if scope == "course" and project_id is None and task_id is None:
            return
        if scope == "project" and project_id is not None and task_id is None:
            if self.session.scalar(
                select(Project.id).where(Project.id == project_id, Project.course_id == course_id)
            ):
                return
        if scope == "task" and project_id is not None and task_id is not None:
            if self.session.scalar(
                select(Task.id)
                .join(Project)
                .where(Task.id == task_id, Project.id == project_id, Project.course_id == course_id)
            ):
                return
        raise DomainError("File association does not belong to the selected course/project/task")

    @staticmethod
    def _context_values(context: CourseTechnicalContext | None) -> dict:
        return {key: list(getattr(context, key, []) or []) for key in _CONTEXT_KEYS}

    def _context_revision(self, course_id: UUID) -> int:
        context = self.session.scalar(
            select(CourseTechnicalContext).where(CourseTechnicalContext.course_id == course_id)
        )
        return context.revision if context else 1

    def _copy_local(self, import_id: UUID, source: Path, relative: str) -> tuple[str, str]:
        relative = self._relative(relative)
        identifier = __import__("uuid").uuid4().hex
        directory = self.store.managed / import_id.hex[:2]
        target = self.store._write_atomic(
            directory, f"{identifier}-{Path(relative).name}", _chunks(source)
        )
        digest = self._hash_file(target)
        return target.relative_to(self.store.managed).as_posix(), digest

    def _hash_file(self, path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            while chunk := stream.read(1024 * 1024):
                digest.update(chunk)
        return digest.hexdigest()

    def _summary(self, record: CourseImport) -> dict:
        return {
            "id": record.id,
            "course_id": record.course_id,
            "revision": record.revision,
            "source_type": record.source_type,
            "source_label": record.source_label,
            "status": record.status,
            "file_count": record.file_count,
            "total_bytes": record.total_bytes,
            "warnings": record.warnings,
            "scanned_at": record.scanned_at,
            "confirmed_at": record.confirmed_at,
        }

    def _file_response(self, file: ImportedFile) -> dict:
        assocs = self.session.scalars(
            select(ImportedFileAssociation).where(ImportedFileAssociation.file_id == file.id)
        ).all()
        return {
            "id": file.id,
            "relative_path": file.relative_path,
            "original_filename": file.original_filename,
            "extension": file.extension,
            "size_bytes": file.size_bytes,
            "modified_at": file.modified_at,
            "sha256": file.sha256,
            "category": file.category,
            "media_type": file.media_type,
            "status": file.scan_status,
            "warnings": file.warnings,
            "metadata": file.metadata_json,
            "duplicate_of": file.duplicate_of,
            "action": file.action,
            "suggested_associations": file.suggested_associations,
            "associations": [
                {
                    "scope": assoc.scope,
                    "project_id": str(assoc.project_id) if assoc.project_id else None,
                    "task_id": str(assoc.task_id) if assoc.task_id else None,
                }
                for assoc in assocs
            ],
            "integrity_status": file.integrity_status,
        }


def _chunks(path: Path):
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            yield chunk
