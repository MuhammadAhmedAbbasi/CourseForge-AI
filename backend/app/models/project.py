from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, EntityMixin, json_default

if TYPE_CHECKING:
    from app.models.course import Course
    from app.models.task import Task


class Project(EntityMixin, Base):
    __tablename__ = "projects"
    __table_args__ = (
        UniqueConstraint("course_id", "position", name="project_course_position"),
        CheckConstraint(
            "status IN ('draft', 'active', 'completed', 'archived')", name="project_status"
        ),
        Index("ix_projects_course_position", "course_id", "position"),
        Index("ix_projects_course_status", "course_id", "status"),
    )

    course_id: Mapped[UUID] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), nullable=False
    )
    title_zh: Mapped[str] = mapped_column(String(500), nullable=False)
    title_en: Mapped[str | None] = mapped_column(String(500))
    description: Mapped[str | None] = mapped_column(Text)
    learning_objectives: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=json_default
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    teaching_hours: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="draft", server_default="draft"
    )

    course: Mapped[Course] = relationship(back_populates="projects")
    tasks: Mapped[list[Task]] = relationship(
        back_populates="project", cascade="all, delete-orphan", order_by="Task.position"
    )
