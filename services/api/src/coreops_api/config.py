"""Application settings, read from environment variables (see .env.example)."""

from decimal import Decimal
from ipaddress import ip_address
from pathlib import Path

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

    # Connection pool for the app login (docs/plans/phase-4.5.md; sized against Postgres's
    # max_connections and each role's limit by check_connection_budget at startup).
    db_pool_size: int = Field(default=5, ge=1, le=50)
    db_max_overflow: int = Field(default=10, ge=0, le=50)
    db_pool_timeout_seconds: float = Field(default=10.0, gt=0, le=60)
    # Connections kept free for dbt (4 threads), the migrator and admin tools.
    db_connection_headroom: int = Field(default=10, ge=0)
    # Chatbot questions that can run at once (each opens one app-login connection for RAG).
    db_chat_in_flight: int = Field(default=5, ge=0)

    api_docs_enabled: bool = True
    trusted_proxies: str = ""
    allow_placeholder_secrets: bool = False

    # --- Chatbot (Phase 4, docs/plans/phase-4.md) ---
    # A blank or placeholder key leaves the chatbot off (503 chat_unconfigured); the API runs.
    anthropic_api_key: SecretStr | None = None
    llm_model_router: str = "claude-sonnet-5-5"
    llm_model_sql: str = "claude-sonnet-5-5"
    llm_model_answer: str = "claude-sonnet-5-5"
    llm_timeout_seconds: float = Field(default=30.0, gt=0, le=120)
    # The chat logins, one per data scope (compose builds these from COREOPS_CHAT_*_PASSWORD).
    chat_exec_database_url: SecretStr | None = None
    chat_support_database_url: SecretStr | None = None
    chat_analyst_database_url: SecretStr | None = None
    chat_daily_questions_per_user: int = Field(default=100, ge=1)
    chat_daily_budget_usd: Decimal = Field(default=Decimal("5"), ge=0)
    # Lets the eval runner tag its turns (skips the spend guards). Unset: eval mode is off.
    chat_eval_key: SecretStr | None = None
    # CI end-to-end only: fixed scripted answers instead of the Anthropic API.
    chat_scripted_llm: bool = False
    embedding_cache_dir: Path = Path("/models")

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

    @field_validator("chat_eval_key", "anthropic_api_key", mode="before")
    @classmethod
    def _blank_is_none(cls, value: object) -> object:
        return None if value == "" else value

    @field_validator("chat_eval_key")
    @classmethod
    def _eval_key_is_long(cls, value: SecretStr | None) -> SecretStr | None:
        if value is not None and len(value.get_secret_value()) < 32:
            raise ValueError("CHAT_EVAL_KEY must be at least 32 characters (or blank)")
        return value

    @field_validator("embedding_cache_dir")
    @classmethod
    def _expand_home(cls, value: Path) -> Path:
        return value.expanduser()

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
        if self.chat_scripted_llm and not self.allow_placeholder_secrets:
            # Scripted answers exist for the CI end-to-end run only; a real server never uses them.
            raise ValueError("CHAT_SCRIPTED_LLM=true is refused unless ALLOW_PLACEHOLDER_SECRETS")
