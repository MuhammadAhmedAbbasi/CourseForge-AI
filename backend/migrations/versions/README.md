# Domain migrations

`20261213_0001_course_management.py` creates the first persistent CF-002 slice:
courses, projects, tasks, and course technical contexts. Review migration operations
before applying them to a database with data. Downgrade drops these tables and is
intended only for disposable databases or a separately planned data migration.
