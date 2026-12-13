from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="CF_", env_file=REPO_ROOT / ".env", extra="ignore", env_ignore_empty=True
    )

    environment: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174",
    ]
    database_url: SecretStr | None = None
    artifact_root: Path = REPO_ROOT / "workspaces"
    ingestion_root: Path = REPO_ROOT / "workspaces" / "ingestion_sources"
    ingestion_processing_timeout_seconds: float = Field(default=15.0, ge=0.1, le=120.0)
    ingestion_processing_memory_mb: int = Field(default=512, ge=128, le=2048)
    ingestion_processing_concurrency: int = Field(default=2, ge=1, le=8)
    ingestion_api_concurrency: int = Field(default=4, ge=1, le=16)

    @field_validator("cors_origins")
    @classmethod
    def explicit_origins(cls, origins: list[str]) -> list[str]:
        for origin in origins:
            parts = urlsplit(origin)
            if (
                parts.scheme not in {"http", "https"}
                or not parts.hostname
                or parts.username is not None
                or parts.password is not None
                or "*" in origin
                or parts.path
                or parts.query
                or parts.fragment
            ):
                raise ValueError("CORS origins must be explicit HTTP(S) origins without paths")
            try:
                _ = parts.port
            except ValueError as exc:
                raise ValueError("Invalid origin port") from exc
        return origins

    @field_validator("database_url")
    @classmethod
    def postgres_only(cls, value: SecretStr | None) -> SecretStr | None:
        if value is not None and not value.get_secret_value().startswith("postgresql+psycopg://"):
            raise ValueError("Use a PostgreSQL URL with the psycopg driver")
        return value

    @field_validator("artifact_root")
    @classmethod
    def absolute_artifact_root(cls, value: Path) -> Path:
        return value.resolve() if value.is_absolute() else (REPO_ROOT / value).resolve()

    @field_validator("ingestion_root")
    @classmethod
    def absolute_ingestion_root(cls, value: Path) -> Path:
        return value.resolve() if value.is_absolute() else (REPO_ROOT / value).resolve()


@lru_cache
def get_settings() -> Settings:
    return Settings()
