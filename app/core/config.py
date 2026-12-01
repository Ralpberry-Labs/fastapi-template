"""Application settings, loaded from environment variables and an optional .env file."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",  # unknown env vars are fine (the host sets many)
    )

    project_name: str = "FastAPI Template"
    environment: Literal["local", "test", "staging", "production"] = "local"
    api_prefix: str = "/api/v1"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    # Security. SECRET_KEY must be set outside local development (see validate_for_production).
    secret_key: SecretStr = SecretStr("change-me-local-only-not-secret-0000000000")
    access_token_expire_minutes: int = Field(default=30, ge=1, le=60 * 24)
    jwt_algorithm: str = "HS256"

    # Database: any SQLAlchemy URL. Postgres in Docker, SQLite for quick local runs and tests.
    database_url: str = "sqlite:///./app.db"

    # Comma-separated list in the env var, e.g. CORS_ORIGINS=https://app.example.com,https://admin.example.com
    cors_origins: str = ""

    # Optional first superuser, created on startup if both are set.
    first_superuser_email: str | None = None
    first_superuser_password: SecretStr | None = None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.environment in ("staging", "production")

    def validate_for_production(self) -> None:
        """Fail fast on unsafe settings outside local/test."""
        if not self.is_production:
            return
        problems = []
        secret = self.secret_key.get_secret_value()
        if secret.startswith("change-me") or len(secret) < 32:
            problems.append("SECRET_KEY must be a random value of at least 32 characters")
        if self.database_url.startswith("sqlite"):
            problems.append("DATABASE_URL should point to a real database server, not SQLite")
        if problems:
            raise RuntimeError("Unsafe configuration: " + "; ".join(problems))


@lru_cache
def get_settings() -> Settings:
    """Cached so the .env file is read once. Tests override it with app.dependency_overrides."""
    return Settings()
