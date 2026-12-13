"""Create persistent course-management tables.

Revision ID: 20261213_0001
Revises:
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261213_0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    uuid = postgresql.UUID(as_uuid=True)
    json_type = postgresql.JSONB(astext_type=sa.Text())

    op.create_table(
        "courses",
        sa.Column("id", uuid, nullable=False),
        sa.Column("revision", sa.Integer(), server_default="1", nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("title_zh", sa.String(length=500), nullable=False),
        sa.Column("title_en", sa.String(length=500), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("positioning", sa.Text(), nullable=True),
        sa.Column("learning_objectives", json_type, nullable=False),
        sa.Column("final_deliverable", sa.Text(), nullable=True),
        sa.Column("original_outline", sa.Text(), nullable=True),
        sa.Column("total_teaching_hours", sa.Numeric(precision=8, scale=2), nullable=True),
        sa.Column("practical_teaching_hours", sa.Numeric(precision=8, scale=2), nullable=True),
        sa.Column(
            "teaching_hours_requirement",
            sa.String(length=20),
            server_default="unspecified",
            nullable=False,
        ),
        sa.Column("status", sa.String(length=20), server_default="draft", nullable=False),
        sa.CheckConstraint(
            "status IN ('draft', 'active', 'completed', 'archived')",
            name="course_status",
        ),
        sa.CheckConstraint(
            "teaching_hours_requirement IN ('exact', 'minimum', 'proposed', 'unspecified')",
            name="course_hours_requirement",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_courses"),
    )
    op.create_index("ix_courses_status_updated_at", "courses", ["status", "updated_at"])
    op.create_index("ix_courses_title_zh", "courses", ["title_zh"])

    op.create_table(
        "projects",
        sa.Column("id", uuid, nullable=False),
        sa.Column("revision", sa.Integer(), server_default="1", nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("course_id", uuid, nullable=False),
        sa.Column("title_zh", sa.String(length=500), nullable=False),
        sa.Column("title_en", sa.String(length=500), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("learning_objectives", json_type, nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("teaching_hours", sa.Numeric(precision=8, scale=2), nullable=True),
        sa.Column("status", sa.String(length=20), server_default="draft", nullable=False),
        sa.CheckConstraint(
            "status IN ('draft', 'active', 'completed', 'archived')",
            name="project_status",
        ),
        sa.ForeignKeyConstraint(
            ["course_id"], ["courses.id"], name="fk_projects_course_id_courses", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_projects"),
        sa.UniqueConstraint("course_id", "position", name="project_course_position"),
    )
    op.create_index("ix_projects_course_position", "projects", ["course_id", "position"])
    op.create_index("ix_projects_course_status", "projects", ["course_id", "status"])

    op.create_table(
        "tasks",
        sa.Column("id", uuid, nullable=False),
        sa.Column("revision", sa.Integer(), server_default="1", nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("project_id", uuid, nullable=False),
        sa.Column("title_zh", sa.String(length=500), nullable=False),
        sa.Column("title_en", sa.String(length=500), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("teaching_hours", sa.Numeric(precision=8, scale=2), nullable=True),
        sa.Column("status", sa.String(length=20), server_default="pending", nullable=False),
        sa.Column(
            "verification_status",
            sa.String(length=20),
            server_default="not_verified",
            nullable=False,
        ),
        sa.Column(
            "approval_status", sa.String(length=20), server_default="not_requested", nullable=False
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'in_progress', 'blocked', 'completed', 'failed', 'cancelled')",
            name="task_status",
        ),
        sa.CheckConstraint(
            "verification_status IN ("
            "'not_verified', 'pending', 'passed', 'failed', 'inconclusive')",
            name="task_verification_status",
        ),
        sa.CheckConstraint(
            "approval_status IN ('not_requested', 'pending', 'approved', 'rejected', 'cancelled')",
            name="task_approval_status",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"], ["projects.id"], name="fk_tasks_project_id_projects", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_tasks"),
        sa.UniqueConstraint("project_id", "position", name="task_project_position"),
    )
    op.create_index("ix_tasks_project_position", "tasks", ["project_id", "position"])
    op.create_index("ix_tasks_project_status", "tasks", ["project_id", "status"])

    op.create_table(
        "course_technical_contexts",
        sa.Column("id", uuid, nullable=False),
        sa.Column("revision", sa.Integer(), server_default="1", nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("course_id", uuid, nullable=False),
        sa.Column("technologies", json_type, nullable=False),
        sa.Column("datasets", json_type, nullable=False),
        sa.Column("models", json_type, nullable=False),
        sa.Column("hardware", json_type, nullable=False),
        sa.Column("constraints", json_type, nullable=False),
        sa.Column("approved_notes", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["course_id"],
            ["courses.id"],
            name="fk_course_technical_contexts_course_id_courses",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_course_technical_contexts"),
        sa.UniqueConstraint("course_id", name="course_technical_context_course"),
    )
    op.create_index(
        "ix_course_technical_context_course_id", "course_technical_contexts", ["course_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_course_technical_context_course_id", table_name="course_technical_contexts")
    op.drop_table("course_technical_contexts")
    op.drop_index("ix_tasks_project_status", table_name="tasks")
    op.drop_index("ix_tasks_project_position", table_name="tasks")
    op.drop_table("tasks")
    op.drop_index("ix_projects_course_status", table_name="projects")
    op.drop_index("ix_projects_course_position", table_name="projects")
    op.drop_table("projects")
    op.drop_index("ix_courses_title_zh", table_name="courses")
    op.drop_index("ix_courses_status_updated_at", table_name="courses")
    op.drop_table("courses")
