"""Create or update the CoreOps Postgres roles, schemas and grants. Safe to run any number of times.

Usage:
    uv run python -m coreops_pipelines.roles      (or: make db-roles)

The roles and grants themselves are defined once, in coreops_core.db_roles (the API's setup
command applies the same definition). This module maps PipelineSettings onto it.

Why a script and not infra/postgres/init: the init folder only runs when the
data volume is first created, and plain SQL there can't read passwords from
the environment.
"""

import structlog

from coreops_core import db_roles
from coreops_core.logging import configure_logging
from coreops_core.secrets import refuse_placeholders
from coreops_pipelines.config import PipelineSettings

log = structlog.get_logger(__name__)


def role_names(settings: PipelineSettings) -> db_roles.RoleNames:
    return db_roles.RoleNames(
        dbt=settings.coreops_dbt_role,
        app=settings.coreops_app_role,
        migrator=settings.coreops_migrator_role,
        chat_exec=settings.coreops_chat_exec_role,
        chat_support=settings.coreops_chat_support_role,
        chat_analyst=settings.coreops_chat_analyst_role,
        retired_chatbot=settings.coreops_retired_chatbot_role,
    )


def role_passwords(settings: PipelineSettings) -> db_roles.RolePasswords:
    return db_roles.RolePasswords(
        dbt=settings.coreops_dbt_password.get_secret_value(),
        app=settings.coreops_app_password.get_secret_value(),
        migrator=settings.coreops_migrator_password.get_secret_value(),
        chat_exec=settings.coreops_chat_exec_password.get_secret_value(),
        chat_support=settings.coreops_chat_support_password.get_secret_value(),
        chat_analyst=settings.coreops_chat_analyst_password.get_secret_value(),
    )


def apply(settings: PipelineSettings) -> None:
    db_roles.apply(
        settings.owner_conninfo(),
        settings.postgres_db,
        role_names(settings),
        role_passwords(settings),
    )


def check_secrets(settings: PipelineSettings) -> None:
    """Refuse .env.example placeholders for the owner password and every role password."""
    passwords = role_passwords(settings)
    refuse_placeholders(
        {
            "POSTGRES_PASSWORD": settings.postgres_password.get_secret_value(),
            "COREOPS_DBT_PASSWORD": passwords.dbt,
            "COREOPS_APP_PASSWORD": passwords.app,
            "COREOPS_MIGRATOR_PASSWORD": passwords.migrator,
            "COREOPS_CHAT_EXEC_PASSWORD": passwords.chat_exec,
            "COREOPS_CHAT_SUPPORT_PASSWORD": passwords.chat_support,
            "COREOPS_CHAT_ANALYST_PASSWORD": passwords.chat_analyst,
        },
        allow=settings.allow_placeholder_secrets,
    )


def main() -> None:
    settings = PipelineSettings()  # values come from .env / the environment
    configure_logging(settings.log_level)
    check_secrets(settings)
    apply(settings)


if __name__ == "__main__":
    main()
