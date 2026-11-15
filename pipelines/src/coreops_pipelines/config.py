"""Pipeline settings, read from the environment and the repo's `.env` file."""

from datetime import date
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class PipelineSettings(BaseSettings):
    """Typed view of the variables in `.env` that the pipelines use.

    The pipelines run on the host, so they reach Postgres on localhost through
    the published port (DB_HOST_PORT), not on the compose network.
    """

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Where downloaded data lives. Outside the repo so worktree cleanup can't delete it.
    data_dir: Path = Field(default=Path("~/dev/coreops-data"))
    # Where `make rag-model` caches the embedding model (Phase 4). Also outside the repo.
    embedding_cache_dir: Path = Field(default=Path("~/dev/coreops-data/models"))

    db_host: str = "localhost"
    db_host_port: int = 5433
    postgres_db: str
    # Owner role: only used to create the other roles.
    postgres_user: str
    postgres_password: SecretStr
    coreops_dbt_password: SecretStr
    coreops_app_password: SecretStr
    coreops_migrator_password: SecretStr
    # The chatbot's three read-only logins (Phase 4), one per data scope.
    coreops_chat_exec_password: SecretStr
    coreops_chat_support_password: SecretStr
    coreops_chat_analyst_password: SecretStr

    # Role names. The defaults are the real roles; only the tests set other names
    # (coreops_test_*), because roles are cluster-wide and the tests must never alter these.
    coreops_dbt_role: str = "coreops_dbt"
    coreops_app_role: str = "coreops_app"
    coreops_migrator_role: str = "coreops_migrator"
    coreops_chat_exec_role: str = "coreops_chat_exec"
    coreops_chat_support_role: str = "coreops_chat_support"
    coreops_chat_analyst_role: str = "coreops_chat_analyst"
    # Phase 1's chatbot role, retired in Phase 4 (make db-roles drops it).
    coreops_retired_chatbot_role: str = "coreops_chatbot_ro"

    # Kaggle credentials. Either the newer single token or the legacy username + key.
    kaggle_api_token: SecretStr | None = None
    kaggle_username: str | None = None
    kaggle_key: SecretStr | None = None

    # The single "today" for every current metric. Unset until the tail rule is approved.
    coreops_as_of_date: date | None = None

    log_level: str = "INFO"
    # `make db-roles` refuses .env.example placeholder passwords unless this is true (CI only).
    allow_placeholder_secrets: bool = False

    @field_validator("data_dir", "embedding_cache_dir")
    @classmethod
    def _expand_home(cls, value: Path) -> Path:
        return value.expanduser()

    @field_validator(
        "coreops_as_of_date", "kaggle_api_token", "kaggle_username", "kaggle_key", mode="before"
    )
    @classmethod
    def _blank_is_none(cls, value: object) -> object:
        return None if value == "" else value

    @property
    def olist_dir(self) -> Path:
        return self.data_dir / "olist"

    def conninfo(self, user: str, password: SecretStr) -> str:
        """libpq connection string for psycopg (password kept out of logs by the caller)."""
        return (
            f"host={self.db_host} port={self.db_host_port} dbname={self.postgres_db} "
            f"user={user} password={password.get_secret_value()}"
        )

    def owner_conninfo(self) -> str:
        return self.conninfo(self.postgres_user, self.postgres_password)

    def dbt_conninfo(self) -> str:
        return self.conninfo(self.coreops_dbt_role, self.coreops_dbt_password)

    def app_conninfo(self) -> str:
        return self.conninfo(self.coreops_app_role, self.coreops_app_password)

    def migrator_conninfo(self) -> str:
        return self.conninfo(self.coreops_migrator_role, self.coreops_migrator_password)

    def chat_conninfo(self, scope: str) -> str:
        """A chat login (scope: exec, support or analyst)."""
        role = getattr(self, f"coreops_chat_{scope}_role")
        password = getattr(self, f"coreops_chat_{scope}_password")
        return self.conninfo(role, password)
