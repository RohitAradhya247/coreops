"""Tests for the dbt wrapper: no run without an as-of date, and secrets stay in env."""

from collections.abc import Callable
from datetime import date
from pathlib import Path

import pytest

from coreops_pipelines.config import PipelineSettings
from coreops_pipelines.dbt_run import DBT_PROJECT_DIR, DbtConfigError, dbt_command, dbt_env

MakeSettings = Callable[..., PipelineSettings]


def test_missing_as_of_date_refuses_to_run(make_settings: MakeSettings) -> None:
    with pytest.raises(DbtConfigError, match="COREOPS_AS_OF_DATE is not set"):
        dbt_env(make_settings(coreops_as_of_date=None), base={})


def test_env_carries_connection_and_as_of_date(make_settings: MakeSettings) -> None:
    settings = make_settings(coreops_as_of_date=date(2018, 8, 19), db_host_port=5433)
    env = dbt_env(settings, base={"PATH": "/usr/bin"})
    assert env["COREOPS_AS_OF_DATE"] == "2018-08-19"
    assert env["DBT_USER"] == "coreops_dbt"
    assert env["DBT_PORT"] == "5433"
    assert env["DBT_PASSWORD"] == settings.coreops_dbt_password.get_secret_value()
    assert env["DBT_PROFILES_DIR"] == str(DBT_PROJECT_DIR)
    assert env["PATH"] == "/usr/bin"  # the caller's environment is kept
    # Role names for the on-run-end grant macro come from settings too.
    assert (env["COREOPS_APP_ROLE"], env["COREOPS_CHATBOT_ROLE"]) == (
        "coreops_app",
        "coreops_chatbot_ro",
    )


def test_env_follows_configured_role_names(make_settings: MakeSettings) -> None:
    settings = make_settings(
        coreops_as_of_date=date(2018, 8, 19),
        coreops_dbt_role="coreops_test_dbt",
        coreops_app_role="coreops_test_app",
        coreops_chatbot_role="coreops_test_chatbot_ro",
    )
    env = dbt_env(settings, base={})
    assert env["DBT_USER"] == "coreops_test_dbt"
    assert env["COREOPS_APP_ROLE"] == "coreops_test_app"
    assert env["COREOPS_CHATBOT_ROLE"] == "coreops_test_chatbot_ro"


def test_password_is_never_on_the_command_line(make_settings: MakeSettings) -> None:
    settings = make_settings(coreops_as_of_date=date(2018, 8, 19))
    command = dbt_command(["build", "--select", "staging"])
    assert settings.coreops_dbt_password.get_secret_value() not in " ".join(command)
    assert Path(command[0]).name == "dbt"
    assert command[1:] == ["build", "--select", "staging"]


def test_project_dir_holds_the_dbt_project() -> None:
    assert (DBT_PROJECT_DIR / "dbt_project.yml").is_file()
    assert (DBT_PROJECT_DIR / "profiles.yml").is_file()
