"""Lazy database wiring only. No domain models, table creation, or implicit I/O."""

from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    pass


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
