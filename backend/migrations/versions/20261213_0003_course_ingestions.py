"""Persist offline course ingestion sources and reviewed drafts.

Revision ID: 20261213_0003
Revises: 20261213_0002
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261213_0003"
down_revision: str | Sequence[str] | None = "20261213_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "course_ingestions",
        sa.Column("source_type", sa.String(length=20), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=True),
        sa.Column("source_sha256", sa.String(length=64), nullable=False),
        sa.Column("source_text", sa.Text(), nullable=False),
        sa.Column("source_file_reference", sa.String(length=200), nullable=True),
        sa.Column("parser_version", sa.String(length=80), nullable=False),
        sa.Column("curriculum", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "warnings",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column(
            "course_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("courses.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column("revision", sa.Integer(), server_default="1", nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "source_type IN ('pasted_text', 'txt', 'markdown', 'json', 'docx', 'pdf')",
            name=op.f("ck_course_ingestions_course_ingestion_source_type"),
        ),
        sa.CheckConstraint(
            "status IN ('uploaded', 'parsed', 'needs_review', 'ready_for_confirmation', "
            "'confirmed', 'failed', 'cancelled')",
            name=op.f("ck_course_ingestions_course_ingestion_status"),
        ),
        sa.CheckConstraint(
            "length(source_sha256) = 64",
            name=op.f("ck_course_ingestions_course_ingestion_sha256"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_course_ingestions")),
    )
    op.create_index(
        "ix_course_ingestions_status_created_at",
        "course_ingestions",
        ["status", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_course_ingestions_status_created_at", table_name="course_ingestions")
    op.drop_table("course_ingestions")
