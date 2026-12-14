"""Persist reviewed existing-course material imports.

Revision ID: 20261214_0005
Revises: 20261213_0004
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261214_0005"
down_revision: str | Sequence[str] | None = "20261213_0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "course_imports",
        sa.Column("course_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_type", sa.String(20), nullable=False),
        sa.Column("source_label", sa.String(255), nullable=False),
        sa.Column("root_id", sa.String(80)),
        sa.Column("relative_directory", sa.String(1024)),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("warnings", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("review", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("file_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_bytes", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("scanned_at", sa.DateTime(timezone=True)),
        sa.Column("confirmed_at", sa.DateTime(timezone=True)),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint(
            "status IN ('draft','scanned','reviewed','confirmed','cancelled')",
            name="ck_course_imports_course_import_status",
        ),
        sa.CheckConstraint(
            "source_type IN ('uploads','local')", name="ck_course_imports_course_import_source_type"
        ),
        sa.ForeignKeyConstraint(["course_id"], ["courses.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_course_imports_course_created", "course_imports", ["course_id", "created_at"]
    )
    op.create_table(
        "imported_files",
        sa.Column("import_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("course_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("relative_path", sa.String(1024), nullable=False),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("extension", sa.String(40), nullable=False, server_default=""),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("modified_at", sa.String(80)),
        sa.Column("sha256", sa.String(64)),
        sa.Column("category", sa.String(80), nullable=False),
        sa.Column("media_type", sa.String(160)),
        sa.Column("scan_status", sa.String(30), nullable=False),
        sa.Column("warnings", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("metadata_json", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("duplicate_of", sa.String(1024)),
        sa.Column(
            "suggested_associations", postgresql.JSONB(), nullable=False, server_default="[]"
        ),
        sa.Column("action", sa.String(20), nullable=False, server_default="skip"),
        sa.Column("storage_kind", sa.String(20)),
        sa.Column("managed_reference", sa.String(1024)),
        sa.Column("external_root_id", sa.String(80)),
        sa.Column("external_relative_path", sa.String(1024)),
        sa.Column("integrity_status", sa.String(30), nullable=False, server_default="not_imported"),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(["course_id"], ["courses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["import_id"], ["course_imports.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("import_id", "relative_path", name="imported_file_path"),
    )
    op.create_index(
        "ix_imported_files_course_category", "imported_files", ["course_id", "category"]
    )
    op.create_table(
        "imported_file_associations",
        sa.Column("file_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("course_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scope", sa.String(20), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True)),
        sa.Column("task_id", postgresql.UUID(as_uuid=True)),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint(
            "scope IN ('course','project','task')",
            name="ck_imported_file_associations_imported_file_scope",
        ),
        sa.ForeignKeyConstraint(["course_id"], ["courses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["file_id"], ["imported_files.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["task_id"], ["tasks.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "file_id",
            "scope",
            "project_id",
            "task_id",
            name="imported_file_assoc",
        ),
    )
    op.create_table(
        "technical_context_revisions",
        sa.Column("course_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("import_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("context_revision", sa.Integer(), nullable=False),
        sa.Column("before_values", postgresql.JSONB(), nullable=False),
        sa.Column("after_values", postgresql.JSONB(), nullable=False),
        sa.Column("source_references", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(["course_id"], ["courses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["import_id"], ["course_imports.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_context_revisions_course_created",
        "technical_context_revisions",
        ["course_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_context_revisions_course_created", table_name="technical_context_revisions")
    op.drop_table("technical_context_revisions")
    op.drop_table("imported_file_associations")
    op.drop_index("ix_imported_files_course_category", table_name="imported_files")
    op.drop_table("imported_files")
    op.drop_index("ix_course_imports_course_created", table_name="course_imports")
    op.drop_table("course_imports")
