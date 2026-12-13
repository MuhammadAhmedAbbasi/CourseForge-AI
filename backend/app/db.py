"""Database wiring and session boundaries; schema changes are owned by Alembic."""

from collections.abc import Generator
from functools import lru_cache

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.models.base import Base  # noqa: F401  # Public metadata import for Alembic/tests.


@lru_cache
def get_engine() -> Engine:
    url = get_settings().database_url
    if url is None:
        raise RuntimeError("Database is not configured; set CF_DATABASE_URL locally")
    return create_engine(
        url.get_secret_value(), pool_pre_ping=True, connect_args={"connect_timeout": 5}
    )


def get_session_factory() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), expire_on_commit=False)


def get_db_session() -> Generator[Session, None, None]:
    """Yield one request-scoped session; callers own transaction boundaries."""
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


def check_database() -> None:
    """Raise if PostgreSQL cannot answer a bounded readiness probe."""
    with get_engine().connect() as connection:
        connection.execute(text("SELECT 1"))
