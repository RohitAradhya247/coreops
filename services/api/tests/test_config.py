"""Tests for the API settings and the startup checks."""

from collections.abc import Callable

import pytest
from pydantic import ValidationError

from coreops_api.config import Settings
from coreops_api.main import create_app
from coreops_core.secrets import PLACEHOLDERS, PlaceholderSecretError

PLACEHOLDER_DB_URL = (
    f"postgresql+psycopg://coreops_app:{PLACEHOLDERS['COREOPS_APP_PASSWORD']}@localhost:1/coreops"
)


def test_cors_origin_list_parses_comma_separated_values(
    make_settings: Callable[..., Settings],
) -> None:
    settings = make_settings(cors_origins="http://a, http://b ,")
    assert settings.cors_origin_list == ["http://a", "http://b"]


def test_wildcard_cors_origin_is_refused(make_settings: Callable[..., Settings]) -> None:
    with pytest.raises(ValidationError, match="exact origins"):
        make_settings(cors_origins="*")


def test_short_jwt_secret_is_refused(make_settings: Callable[..., Settings]) -> None:
    with pytest.raises(ValidationError, match="at least 32 bytes"):
        make_settings(jwt_secret="too-short")


def test_bad_trusted_proxy_is_refused(make_settings: Callable[..., Settings]) -> None:
    with pytest.raises(ValidationError):
        make_settings(trusted_proxies="10.0.0.1, not-an-ip")


@pytest.mark.parametrize(
    "overrides",
    [
        {"jwt_secret": PLACEHOLDERS["JWT_SECRET"]},
        {"database_url": PLACEHOLDER_DB_URL},
    ],
)
def test_startup_refuses_placeholder_secrets(
    make_settings: Callable[..., Settings], overrides: dict[str, str]
) -> None:
    with pytest.raises(PlaceholderSecretError):
        create_app(make_settings(**overrides))


def test_startup_allows_placeholders_with_the_ci_flag(
    make_settings: Callable[..., Settings],
) -> None:
    settings = make_settings(
        jwt_secret=PLACEHOLDERS["JWT_SECRET"],
        database_url=PLACEHOLDER_DB_URL,
        allow_placeholder_secrets=True,
    )
    assert create_app(settings).title == "CoreOps API"
