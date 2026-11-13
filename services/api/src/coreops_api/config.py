"""Application settings, read from environment variables (see .env.example)."""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed view of the environment. Field names map to upper-case env vars."""

    model_config = SettingsConfigDict(extra="ignore")

    database_url: str
    # Comma-separated list, e.g. "http://localhost:3001,http://127.0.0.1:3001"
    cors_origins: str = Field(default="http://localhost:3001")
    log_level: str = Field(default="INFO")

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]
