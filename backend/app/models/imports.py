"""Course-scoped existing-material inventories and provenance revisions."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, EntityMixin


class CourseImport(EntityMixin, Base):
    __tablename__ = "course_imports"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'scanned', 'reviewed', 'confirmed', 'cancelled')",
            name="course_import_status",
        ),
        CheckConstraint("source_type IN ('uploads', 'local')", name="course_import_source_type"),
        Index("ix_course_imports_course_created", "course_id", "created_at"),
    )

    course_id: Mapped[UUID] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"))
    source_type: Mapped[str] = mapped_column(String(20), nullable=False)
    source_label: Mapped[str] = mapped_column(String(255), nullable=False)
    root_id: Mapped[str | None] = mapped_column(String(80))
    relative_directory: Mapped[str | None] = mapped_column(String(1024))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    warnings: Mapped[list] = mapped_column(JSONB, nullable=False, default=list, server_default="[]")
    review: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, server_default="{}")
    file_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    scanned_at: Mapped[object | None] = mapped_column(DateTime(timezone=True))
    confirmed_at: Mapped[object | None] = mapped_column(DateTime(timezone=True))


class ImportedFile(EntityMixin, Base):
    __tablename__ = "imported_files"
    __table_args__ = (
        UniqueConstraint("import_id", "relative_path", name="imported_file_path"),
        Index("ix_imported_files_course_category", "course_id", "category"),
    )

    import_id: Mapped[UUID] = mapped_column(ForeignKey("course_imports.id", ondelete="CASCADE"))
    course_id: Mapped[UUID] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"))
    relative_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    extension: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    modified_at: Mapped[str | None] = mapped_column(String(80))
    sha256: Mapped[str | None] = mapped_column(String(64))
    category: Mapped[str] = mapped_column(String(80), nullable=False)
    media_type: Mapped[str | None] = mapped_column(String(160))
    scan_status: Mapped[str] = mapped_column(String(30), nullable=False)
    warnings: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    metadata_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    duplicate_of: Mapped[str | None] = mapped_column(String(1024))
    suggested_associations: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    action: Mapped[str] = mapped_column(String(20), nullable=False, default="skip")
    storage_kind: Mapped[str | None] = mapped_column(String(20))
    managed_reference: Mapped[str | None] = mapped_column(String(1024))
    external_root_id: Mapped[str | None] = mapped_column(String(80))
    external_relative_path: Mapped[str | None] = mapped_column(String(1024))
    integrity_status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="not_imported"
    )


class ImportedFileAssociation(EntityMixin, Base):
    __tablename__ = "imported_file_associations"
    __table_args__ = (
        CheckConstraint("scope IN ('course', 'project', 'task')", name="imported_file_scope"),
        UniqueConstraint("file_id", "scope", "project_id", "task_id", name="imported_file_assoc"),
    )

    file_id: Mapped[UUID] = mapped_column(ForeignKey("imported_files.id", ondelete="CASCADE"))
    course_id: Mapped[UUID] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"))
    scope: Mapped[str] = mapped_column(String(20), nullable=False)
    project_id: Mapped[UUID | None] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    task_id: Mapped[UUID | None] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"))


class TechnicalContextRevision(EntityMixin, Base):
    __tablename__ = "technical_context_revisions"
    __table_args__ = (Index("ix_context_revisions_course_created", "course_id", "created_at"),)

    course_id: Mapped[UUID] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"))
    import_id: Mapped[UUID] = mapped_column(ForeignKey("course_imports.id", ondelete="CASCADE"))
    context_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    before_values: Mapped[dict] = mapped_column(JSONB, nullable=False)
    after_values: Mapped[dict] = mapped_column(JSONB, nullable=False)
    source_references: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
