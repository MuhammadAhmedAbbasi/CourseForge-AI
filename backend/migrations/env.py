import app.models  # noqa: F401  # Register all domain tables before reading metadata.
from alembic import context
from app.core.config import get_settings
from app.db import Base, get_engine

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    # Pass the URL directly, avoiding ConfigParser percent interpolation of passwords.
    url = get_settings().database_url
    if url is None:
        raise RuntimeError("Set CF_DATABASE_URL before running Alembic")
    context.configure(
        url=url.get_secret_value(), target_metadata=target_metadata, literal_binds=True
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = get_engine()
    try:
        with engine.connect() as connection:
            context.configure(connection=connection, target_metadata=target_metadata)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
