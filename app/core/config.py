"""Environment-backed application settings."""

from functools import lru_cache
from pathlib import Path

from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Settings loaded from environment variables and an optional .env file."""

    app_name: str = "InsightPulse API"
    api_v1_prefix: str = "/api/v1"
    debug: bool = False
    database_url: str = (
        "postgresql+psycopg://insightpulse:change-me@127.0.0.1:55480/insightpulse"
    )
    jwt_secret_key: SecretStr | None = None
    jwt_issuer: str = "insightpulse"
    access_token_expire_minutes: int = Field(default=30, ge=1, le=1440)
    upload_dir: Path = Path("uploads")
    max_upload_bytes: int = Field(default=10_000_000, ge=1_024, le=100_000_000)
    max_dataset_rows: int = Field(default=10_000, ge=1, le=100_000)
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    assistant_provider: Literal["extractive", "ollama"] = "ollama"
    ollama_model: str = Field(default="mistral", pattern=r"^[a-zA-Z0-9_.-]+(:[a-zA-Z0-9_.-]+)?$")
    ollama_port: int = Field(default=11434, ge=1, le=65535)
    ollama_threads: int | None = Field(default=None, ge=1, le=128)
    ollama_timeout: float = Field(default=120, ge=1, le=600)
    sentiment_model: str = "airzipm/sentiment-analysis-muril-v2"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="INSIGHTPULSE_",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    """Return one settings object per process."""
    return Settings()
