"""Retain original parsed values and deliberate review corrections.

Revision ID: 20261213_0004
Revises: 20261213_0003
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261213_0004"
down_revision: str | Sequence[str] | None = "20261213_0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "course_ingestions",
        sa.Column("source_curriculum", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "course_ingestions",
        sa.Column(
            "review_changes",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )
    op.execute("UPDATE course_ingestions SET source_curriculum = curriculum")
    op.alter_column(
        "course_ingestions",
        "source_curriculum",
        existing_type=postgresql.JSONB(astext_type=sa.Text()),
        nullable=False,
    )


def downgrade() -> None:
    op.drop_column("course_ingestions", "review_changes")
    op.drop_column("course_ingestions", "source_curriculum")
