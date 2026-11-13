"""Tests for the placeholder-secret check."""

import re
from pathlib import Path

import pytest

from coreops_core.secrets import (
    PLACEHOLDERS,
    PlaceholderSecretError,
    placeholder_names,
    refuse_placeholders,
)

ENV_EXAMPLE = Path(__file__).resolve().parents[3] / ".env.example"


def env_example_values() -> dict[str, str]:
    pattern = re.compile(r"^([A-Z_]+)=(.*)$")
    matches = (pattern.match(line.strip()) for line in ENV_EXAMPLE.read_text().splitlines())
    return {m[1]: m[2] for m in matches if m}


def test_placeholders_match_env_example() -> None:
    example = env_example_values()
    for name, placeholder in PLACEHOLDERS.items():
        assert example.get(name) == placeholder, name


def test_placeholder_is_refused_and_named_without_its_value() -> None:
    with pytest.raises(PlaceholderSecretError) as excinfo:
        refuse_placeholders({"JWT_SECRET": PLACEHOLDERS["JWT_SECRET"]}, allow=False)
    message = str(excinfo.value)
    assert "JWT_SECRET" in message
    assert PLACEHOLDERS["JWT_SECRET"] not in message


def test_placeholder_is_allowed_with_the_ci_flag() -> None:
    refuse_placeholders({"JWT_SECRET": PLACEHOLDERS["JWT_SECRET"]}, allow=True)


def test_real_values_and_unset_values_pass() -> None:
    refuse_placeholders({"JWT_SECRET": "x" * 40, "DEMO_ADMIN_PASSWORD": None}, allow=False)


def test_a_placeholder_in_the_wrong_variable_is_caught() -> None:
    assert placeholder_names({"COREOPS_MIGRATOR_PASSWORD": PLACEHOLDERS["COREOPS_APP_PASSWORD"]})
