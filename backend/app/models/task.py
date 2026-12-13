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
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, EntityMixin

if TYPE_CHECKING:
    from app.models.project import Project


class Task(EntityMixin, Base):
    __tablename__ = "tasks"
    __table_args__ = (
        UniqueConstraint("project_id", "position", name="task_project_position"),
        CheckConstraint(
            "status IN ('pending', 'in_progress', 'blocked', 'completed', 'failed', 'cancelled')",
            name="task_status",
        ),
        CheckConstraint(
            "verification_status IN ("
            "'not_verified', 'pending', 'passed', 'failed', 'inconclusive')",
            name="task_verification_status",
        ),
        CheckConstraint(
            "approval_status IN ('not_requested', 'pending', 'approved', 'rejected', 'cancelled')",
            name="task_approval_status",
        ),
        Index("ix_tasks_project_position", "project_id", "position"),
        Index("ix_tasks_project_status", "project_id", "status"),
    )

    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    title_zh: Mapped[str] = mapped_column(String(500), nullable=False)
    title_en: Mapped[str | None] = mapped_column(String(500))
    description: Mapped[str | None] = mapped_column(Text)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    teaching_hours: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="pending", server_default="pending"
    )
    verification_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="not_verified", server_default="not_verified"
    )
    approval_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="not_requested", server_default="not_requested"
    )

    project: Mapped[Project] = relationship(back_populates="tasks")
