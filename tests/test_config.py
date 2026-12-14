import pytest
from app.core.config import REPO_ROOT, Settings
from app.db import Base, get_engine
from pydantic import ValidationError


@pytest.mark.parametrize(
    "origin",
    [
        "*",
        "https://*.example.com",
        "http://localhost:5173/",
        "file:///tmp",
        "https://user:pass@example.com",
        "http://localhost:99999",
    ],
)
def test_cors_rejects_non_origins(origin):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, cors_origins=[origin])


def test_environment_settings(monkeypatch):
    monkeypatch.setenv("CF_ENVIRONMENT", "test")
    monkeypatch.setenv("CF_CORS_ORIGINS", '["http://localhost:8080"]')
    settings = Settings(_env_file=None, artifact_root="workspaces")
    assert settings.environment == "test"
    assert settings.cors_origins == ["http://localhost:8080"]
    assert settings.artifact_root == REPO_ROOT / "workspaces"


def test_database_url_is_secret_and_postgres_only():
    value = "postgresql+psycopg://user:private-value@localhost/test"
    settings = Settings(_env_file=None, database_url=value)
    assert "private-value" not in repr(settings)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, database_url="sqlite:///test.db")


def test_database_is_lazy_and_models_are_registered(monkeypatch):
    monkeypatch.setattr("app.db.get_settings", lambda: Settings(_env_file=None, database_url=None))
    get_engine.cache_clear()
    with pytest.raises(RuntimeError, match="not configured"):
        get_engine()
    assert set(Base.metadata.tables) == {
        "courses",
        "projects",
        "tasks",
        "course_technical_contexts",
        "course_ingestions",
        "course_imports",
        "imported_files",
        "imported_file_associations",
        "technical_context_revisions",
    }
