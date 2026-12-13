"""Persistent source provenance and reviewed curriculum drafts."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, EntityMixin


class CourseIngestion(EntityMixin, Base):
    __tablename__ = "course_ingestions"
    __table_args__ = (
        CheckConstraint(
            "source_type IN ('pasted_text', 'txt', 'markdown', 'json', 'docx', 'pdf')",
            name="course_ingestion_source_type",
        ),
        CheckConstraint(
            "status IN ('uploaded', 'parsed', 'needs_review', 'ready_for_confirmation', "
            "'confirmed', 'failed', 'cancelled')",
            name="course_ingestion_status",
        ),
        CheckConstraint("length(source_sha256) = 64", name="course_ingestion_sha256"),
        Index("ix_course_ingestions_status_created_at", "status", "created_at"),
    )

    source_type: Mapped[str] = mapped_column(String(20), nullable=False)
    original_filename: Mapped[str | None] = mapped_column(String(255))
    source_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    source_text: Mapped[str] = mapped_column(Text, nullable=False)
    source_file_reference: Mapped[str | None] = mapped_column(String(200))
    parser_version: Mapped[str] = mapped_column(String(80), nullable=False)
    curriculum: Mapped[dict] = mapped_column(JSONB, nullable=False)
    source_curriculum: Mapped[dict] = mapped_column(JSONB, nullable=False)
    review_changes: Mapped[list] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    warnings: Mapped[list] = mapped_column(JSONB, nullable=False, default=list, server_default="[]")
    status: Mapped[str] = mapped_column(String(40), nullable=False)
    course_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("courses.id", ondelete="SET NULL"), nullable=True
    )
