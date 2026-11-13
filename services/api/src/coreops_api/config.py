"""Application settings, read from environment variables (see .env.example)."""

from ipaddress import ip_address

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

from coreops_core.secrets import refuse_placeholders

JWT_SECRET_MIN_BYTES = 32


class Settings(BaseSettings):
    """Typed view of the environment. Field names map to upper-case env vars."""

    model_config = SettingsConfigDict(extra="ignore")

    # The API connects as coreops_app (SELECT on marts, INSERT on the audit log, no DDL).
    database_url: SecretStr
    # Comma-separated list, e.g. "http://localhost:3001,http://127.0.0.1:3001"
    cors_origins: str = Field(default="http://localhost:3001")
    log_level: str = Field(default="INFO")

    jwt_secret: SecretStr
    jwt_access_ttl_minutes: int = Field(default=30, ge=1, le=24 * 60)

    login_max_failures_per_email: int = Field(default=5, ge=1)
    login_max_failures_per_ip: int = Field(default=20, ge=1)
    login_window_minutes: int = Field(default=15, ge=1)

    api_docs_enabled: bool = True
    trusted_proxies: str = ""
    allow_placeholder_secrets: bool = False

    @field_validator("jwt_secret")
    @classmethod
    def _secret_is_long_enough(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value().encode()) < JWT_SECRET_MIN_BYTES:
            raise ValueError(f"JWT_SECRET must be at least {JWT_SECRET_MIN_BYTES} bytes")
        return value

    @field_validator("cors_origins")
    @classmethod
    def _no_wildcard_origin(cls, value: str) -> str:
        if "*" in value:
            raise ValueError("CORS_ORIGINS must list exact origins; '*' is not allowed")
        return value

    @field_validator("trusted_proxies")
    @classmethod
    def _proxies_are_ip_addresses(cls, value: str) -> str:
        for item in value.split(","):
            if item.strip():
                ip_address(item.strip())  # raises ValueError on a bad entry
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def trusted_proxy_list(self) -> frozenset[str]:
        return frozenset(p.strip() for p in self.trusted_proxies.split(",") if p.strip())

    def refuse_placeholder_secrets(self) -> None:
        """Startup check: no secret may still have its .env.example value."""
        db_password = make_url(self.database_url.get_secret_value()).password
        refuse_placeholders(
            {
                "JWT_SECRET": self.jwt_secret.get_secret_value(),
                "DATABASE_URL (password)": str(db_password) if db_password else None,
            },
            allow=self.allow_placeholder_secrets,
        )
