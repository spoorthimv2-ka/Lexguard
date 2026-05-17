"""
Application configuration.

Only Groq and Google AI Studio are used for AI features. File storage is local,
auth is self-signed HS256 JWT, and vector search is local SQLite plus numpy.
"""

from __future__ import annotations

import json
from functools import lru_cache
from typing import List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Central configuration loaded from environment variables and .env."""

    NODE_ENV: str = "development"
    APP_NAME: str = "LexGuard"
    APP_VERSION: str = "0.1.0"
    APP_SECRET_KEY: str = "change-me-32-char-min"
    API_SERVER_PORT: int = 8000
    DEBUG: bool = True
    ALLOWED_CORS_ORIGINS: List[str] = Field(default_factory=lambda: ["http://localhost:3000"])

    DB_HOST: str = "localhost"
    DB_PORT: int = 5432
    DB_USER: str = "lexguard_user"
    DB_PASSWORD: str = "lexguard_password"
    DB_NAME: str = "lexguard_dev"
    DB_SSL_MODE: str = "disable"

    REDIS_BROKER_URL: str = "redis://localhost:6379/0"
    REDIS_CACHE_URL: str = "redis://localhost:6379/1"
    CELERY_RESULT_BACKEND_URL: str = "redis://localhost:6379/2"
    RABBITMQ_URL: str = "amqp://guest:guest@localhost:5672/"
    RABBITMQ_QUEUE: str = "lexguard_documents"

    GROQ_API_KEY: str = ""
    GROQ_BASE_MODEL: str = "llama-3.3-70b-versatile"
    GOOGLE_AI_STUDIO_API_KEY: str = ""
    GEMINI_EMBEDDING_MODEL: str = "models/text-embedding-004"
    GEMINI_VISION_MODEL: str = "gemini-1.5-flash"

    LOCAL_UPLOAD_DIR: str = "./uploads"
    LOCAL_VECTOR_DB_PATH: str = "./data/vectors.db"

    JWT_SECRET_KEY: str = "change-me-to-random-secret-min-32-chars"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440

    RATE_LIMIT_PER_MINUTE: int = 100

    @field_validator("ALLOWED_CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: str | List[str]) -> List[str]:
        """Accept JSON list strings or comma-separated strings."""
        if isinstance(value, str):
            try:
                parsed = json.loads(value)
                if isinstance(parsed, list):
                    return parsed
            except json.JSONDecodeError:
                return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @property
    def CORS_ORIGINS(self) -> List[str]:
        """Backward-compatible name used by main.py."""
        return self.ALLOWED_CORS_ORIGINS

    @property
    def REDIS_URL(self) -> str:
        """Redis URL used by rate limiting and cache callers."""
        return self.REDIS_CACHE_URL

    @property
    def CELERY_BROKER_URL(self) -> str:
        """Celery broker URL."""
        return self.RABBITMQ_URL

    @property
    def CELERY_RESULT_BACKEND(self) -> str:
        """Celery result backend URL."""
        return self.CELERY_RESULT_BACKEND_URL

    @property
    def async_database_url(self) -> str:
        """Build the async SQLAlchemy URL."""
        ssl = "" if self.DB_SSL_MODE == "disable" else f"?ssl={self.DB_SSL_MODE}"
        return (
            f"postgresql+asyncpg://{self.DB_USER}:{self.DB_PASSWORD}"
            f"@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}{ssl}"
        )

    @property
    def sync_database_url(self) -> str:
        """Build the sync SQLAlchemy URL for Alembic and Celery."""
        ssl = "" if self.DB_SSL_MODE == "disable" else f"?sslmode={self.DB_SSL_MODE}"
        return (
            f"postgresql+psycopg://{self.DB_USER}:{self.DB_PASSWORD}"
            f"@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}{ssl}"
        )

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "case_sensitive": True,
        "extra": "ignore",
    }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings singleton."""
    return Settings()
