# Domain migrations

Intentionally no domain revisions in CF-001. `upgrade head` can initialize Alembic's
version bookkeeping, but does not create CourseForge entities. Review the first
domain migration and its downgrade in a later task before applying it.
