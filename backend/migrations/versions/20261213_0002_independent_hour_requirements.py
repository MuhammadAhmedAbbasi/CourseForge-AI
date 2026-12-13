"""Split the shared course teaching-hour qualifier into independent values.

Revision ID: 20261213_0002
Revises: 20261213_0001
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261213_0002"
down_revision: str | Sequence[str] | None = "20261213_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

QUALIFIERS = "('exact', 'minimum', 'proposed', 'unspecified')"


def upgrade() -> None:
    op.add_column(
        "courses",
        sa.Column("total_teaching_hours_requirement", sa.String(length=20), nullable=True),
    )
    op.add_column(
        "courses",
        sa.Column("practical_teaching_hours_requirement", sa.String(length=20), nullable=True),
    )
    op.execute(
        "UPDATE courses SET total_teaching_hours_requirement = teaching_hours_requirement, "
        "practical_teaching_hours_requirement = teaching_hours_requirement"
    )
    op.alter_column(
        "courses",
        "total_teaching_hours_requirement",
        existing_type=sa.String(length=20),
        nullable=False,
        server_default="unspecified",
    )
    op.alter_column(
        "courses",
        "practical_teaching_hours_requirement",
        existing_type=sa.String(length=20),
        nullable=False,
        server_default="unspecified",
    )
    op.drop_constraint(op.f("ck_courses_course_hours_requirement"), "courses", type_="check")
    op.drop_column("courses", "teaching_hours_requirement")
    op.create_check_constraint(
        "course_total_hours_requirement",
        "courses",
        f"total_teaching_hours_requirement IN {QUALIFIERS}",
    )
    op.create_check_constraint(
        "course_practical_hours_requirement",
        "courses",
        f"practical_teaching_hours_requirement IN {QUALIFIERS}",
    )


def downgrade() -> None:
    op.add_column(
        "courses",
        sa.Column("teaching_hours_requirement", sa.String(length=20), nullable=True),
    )
    # A legacy shared qualifier cannot encode differing values. Preserve the total
    # qualifier on downgrade; the practical qualifier is necessarily lost.
    op.execute("UPDATE courses SET teaching_hours_requirement = total_teaching_hours_requirement")
    op.alter_column(
        "courses",
        "teaching_hours_requirement",
        existing_type=sa.String(length=20),
        nullable=False,
        server_default="unspecified",
    )
    op.drop_constraint(
        op.f("ck_courses_course_practical_hours_requirement"), "courses", type_="check"
    )
    op.drop_constraint(
        op.f("ck_courses_course_total_hours_requirement"), "courses", type_="check"
    )
    op.drop_column("courses", "practical_teaching_hours_requirement")
    op.drop_column("courses", "total_teaching_hours_requirement")
    op.create_check_constraint(
        "course_hours_requirement",
        "courses",
        f"teaching_hours_requirement IN {QUALIFIERS}",
    )
