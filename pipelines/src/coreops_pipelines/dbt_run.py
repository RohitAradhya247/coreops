"""Run dbt with settings from `.env`, so there is one reader of configuration.

Usage:
    uv run python -m coreops_pipelines.dbt_run build      (or: make dbt-build)
    uv run python -m coreops_pipelines.dbt_run test --select staging

Any arguments are passed straight to dbt. The wrapper:
- refuses to run without COREOPS_AS_OF_DATE, because every window and maturity flag
  depends on it and dbt must never fall back to "today";
- passes the connection values and the as-of date through the subprocess environment
  only (profiles.yml reads them with env_var()), never on the command line or in logs;
- points dbt at the project in pipelines/dbt;
- after `build` or `run`, grants the chatbot's logins their columns of the `chat` views again
  (dbt drops and recreates views, and their grants with them; coreops_core.chat_access).
"""

import os
import subprocess
import sys
from pathlib import Path

import structlog

from coreops_core.db_roles import apply_chat_grants
from coreops_core.logging import configure_logging
from coreops_pipelines.config import PipelineSettings
from coreops_pipelines.roles import role_names

log = structlog.get_logger(__name__)

DBT_PROJECT_DIR = Path(__file__).resolve().parents[2] / "dbt"
# dbt commands that (re)create the chat views, after which their column grants are re-applied.
BUILDING_COMMANDS = frozenset({"build", "run"})


class DbtConfigError(RuntimeError):
    """dbt cannot run with the current settings."""


def dbt_env(settings: PipelineSettings, base: dict[str, str] | None = None) -> dict[str, str]:
    """Environment for the dbt subprocess: connection values plus the as-of date."""
    if settings.coreops_as_of_date is None:
        raise DbtConfigError(
            "COREOPS_AS_OF_DATE is not set. Set it in .env (approved value: 2018-08-19)."
        )
    env = dict(os.environ if base is None else base)
    env.update(
        {
            "DBT_HOST": settings.db_host,
            "DBT_PORT": str(settings.db_host_port),
            "DBT_DBNAME": settings.postgres_db,
            "DBT_USER": settings.coreops_dbt_role,
            # Read by macros/grant_marts_select.sql (the on-run-end grant backstop).
            "COREOPS_APP_ROLE": settings.coreops_app_role,
            "DBT_PASSWORD": settings.coreops_dbt_password.get_secret_value(),
            "COREOPS_AS_OF_DATE": settings.coreops_as_of_date.isoformat(),
            "DBT_PROFILES_DIR": str(DBT_PROJECT_DIR),
            "DBT_PROJECT_DIR": str(DBT_PROJECT_DIR),
        }
    )
    return env


def dbt_command(args: list[str]) -> list[str]:
    """The dbt executable that sits next to this interpreter, plus the given arguments."""
    return [str(Path(sys.executable).with_name("dbt")), *args]


def run(settings: PipelineSettings, args: list[str]) -> int:
    env = dbt_env(settings)
    log.info(
        "dbt_start",
        args=args,
        as_of_date=env["COREOPS_AS_OF_DATE"],
        project=str(DBT_PROJECT_DIR),
    )
    # Fixed executable, no shell; dbt's own output streams straight to the terminal.
    result = subprocess.run(dbt_command(args), env=env, cwd=DBT_PROJECT_DIR, check=False)
    log.info("dbt_finished", returncode=result.returncode)
    if args and args[0] in BUILDING_COMMANDS:
        # Even after a failed build: grant on whatever views exist now (it only ever narrows to
        # the catalog), so a partly built schema is never left with stale or missing grants.
        apply_chat_grants(settings.dbt_conninfo(), role_names(settings))
    return result.returncode


def main() -> None:
    settings = PipelineSettings()  # values come from .env / the environment
    configure_logging(settings.log_level)
    args = sys.argv[1:] or ["build"]
    try:
        code = run(settings, args)
    except DbtConfigError as exc:
        log.error("dbt_not_run", error=str(exc))
        raise SystemExit(2) from exc
    raise SystemExit(code)


if __name__ == "__main__":
    main()
