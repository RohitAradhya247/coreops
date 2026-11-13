"""Tests for pipeline settings."""

from collections.abc import Callable
from pathlib import Path

from coreops_pipelines.config import PipelineSettings

MakeSettings = Callable[..., PipelineSettings]


def test_data_dir_expands_home(make_settings: MakeSettings) -> None:
    settings = make_settings(data_dir="~/somewhere")
    assert settings.data_dir == Path.home() / "somewhere"


def test_blank_values_mean_unset(make_settings: MakeSettings) -> None:
    settings = make_settings(coreops_as_of_date="", kaggle_api_token="")
    assert settings.coreops_as_of_date is None
    assert settings.kaggle_api_token is None


def test_conninfo_uses_published_port_and_role(make_settings: MakeSettings) -> None:
    settings = make_settings(db_host_port=5433)
    info = settings.dbt_conninfo()
    assert "port=5433" in info and "user=coreops_dbt" in info and "password=dbt-pw" in info


def test_secrets_are_hidden_in_repr(make_settings: MakeSettings) -> None:
    settings = make_settings(kaggle_api_token="super-secret-token")
    assert "super-secret-token" not in repr(settings)
