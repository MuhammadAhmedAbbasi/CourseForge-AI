from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, EntityMixin, json_default

if TYPE_CHECKING:
    from app.models.project import Project


class Course(EntityMixin, Base):
    __tablename__ = "courses"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'active', 'completed', 'archived')", name="course_status"
        ),
        CheckConstraint(
            "total_teaching_hours_requirement IN ('exact', 'minimum', 'proposed', 'unspecified')",
            name="course_total_hours_requirement",
        ),
        CheckConstraint(
            "practical_teaching_hours_requirement IN ("
            "'exact', 'minimum', 'proposed', 'unspecified')",
            name="course_practical_hours_requirement",
        ),
        Index("ix_courses_status_updated_at", "status", "updated_at"),
        Index("ix_courses_title_zh", "title_zh"),
    )

    title_zh: Mapped[str] = mapped_column(String(500), nullable=False)
    title_en: Mapped[str | None] = mapped_column(String(500))
    description: Mapped[str | None] = mapped_column(Text)
    positioning: Mapped[str | None] = mapped_column(Text)
    learning_objectives: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=json_default
    )
    final_deliverable: Mapped[str | None] = mapped_column(Text)
    original_outline: Mapped[str | None] = mapped_column(Text)
    total_teaching_hours: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    practical_teaching_hours: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    total_teaching_hours_requirement: Mapped[str] = mapped_column(
        String(20), nullable=False, default="unspecified", server_default="unspecified"
    )
    practical_teaching_hours_requirement: Mapped[str] = mapped_column(
        String(20), nullable=False, default="unspecified", server_default="unspecified"
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="draft", server_default="draft"
    )

    projects: Mapped[list[Project]] = relationship(
        back_populates="course", cascade="all, delete-orphan", order_by="Project.position"
    )
    technical_context: Mapped[CourseTechnicalContext | None] = relationship(
        back_populates="course", cascade="all, delete-orphan", uselist=False
    )


class CourseTechnicalContext(EntityMixin, Base):
    __tablename__ = "course_technical_contexts"
    __table_args__ = (
        UniqueConstraint("course_id", name="course_technical_context_course"),
        Index("ix_course_technical_context_course_id", "course_id"),
    )

    course_id: Mapped[UUID] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), nullable=False
    )
    technologies: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=json_default)
    datasets: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=json_default)
    models: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=json_default)
    hardware: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=json_default)
    constraints: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=json_default)
    approved_notes: Mapped[str | None] = mapped_column(Text)

    course: Mapped[Course] = relationship(back_populates="technical_context")
