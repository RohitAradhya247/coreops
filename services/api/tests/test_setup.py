"""Tests for the setup command: demo users and the placeholder-secret refusal."""

from collections.abc import Iterator

import psycopg
import pytest

from coreops_api.auth.passwords import verify_password
from coreops_api.auth.roles import Role
from coreops_api.setup import (
    SetupError,
    check_demo_passwords,
    check_role_secrets,
    demo_email,
    seed_users,
)
from coreops_core.secrets import PLACEHOLDERS, PlaceholderSecretError

from .conftest import ApiTestDb, setup_settings_for


def hashes(api_db: ApiTestDb) -> dict[str, str]:
    with psycopg.connect(api_db.conninfo("owner")) as conn:
        rows = conn.execute("SELECT email, password_hash FROM app.users").fetchall()
    return {str(email): str(h) for email, h in rows}


@pytest.fixture
def reseed(api_db: ApiTestDb) -> Iterator[None]:
    """Restore the standard test passwords after a test that changes one."""
    yield
    seed_users(api_db.setup)


def test_one_active_demo_user_per_role(api_db: ApiTestDb) -> None:
    with psycopg.connect(api_db.conninfo("owner")) as conn:
        rows = conn.execute(
            "SELECT email, role, is_active FROM app.users "
            "WHERE email LIKE '%%@coreops.example' ORDER BY role"
        ).fetchall()
    assert rows == sorted(
        [(demo_email(role), role.value, True) for role in Role], key=lambda r: r[1]
    )


def test_reseeding_with_the_same_passwords_keeps_the_hashes(api_db: ApiTestDb) -> None:
    before = hashes(api_db)
    result = seed_users(api_db.setup)
    assert result.created == [] and result.password_updated == []
    assert hashes(api_db) == before


@pytest.mark.usefixtures("reseed")
def test_a_changed_password_is_rehashed(api_db: ApiTestDb) -> None:
    settings = setup_settings_for(
        api_db.server, api_db.name, demo_admin_password="a-new-admin-password"
    )
    result = seed_users(settings)
    assert result.password_updated == [demo_email(Role.ADMIN)]
    assert verify_password(hashes(api_db)[demo_email(Role.ADMIN)], "a-new-admin-password")


def test_passwords_are_stored_as_argon2id_hashes(api_db: ApiTestDb) -> None:
    for stored in hashes(api_db).values():
        assert stored.startswith("$argon2id$")


def test_short_demo_password_is_refused(api_db: ApiTestDb) -> None:
    settings = setup_settings_for(api_db.server, api_db.name, demo_exec_password="short")
    with pytest.raises(SetupError, match="DEMO_EXEC_PASSWORD"):
        check_demo_passwords(settings)


def test_placeholder_demo_password_is_refused(api_db: ApiTestDb) -> None:
    settings = setup_settings_for(
        api_db.server, api_db.name, demo_admin_password=PLACEHOLDERS["DEMO_ADMIN_PASSWORD"]
    )
    with pytest.raises(PlaceholderSecretError, match="DEMO_ADMIN_PASSWORD"):
        check_demo_passwords(settings)


def test_placeholder_demo_password_is_allowed_with_the_ci_flag(api_db: ApiTestDb) -> None:
    settings = setup_settings_for(
        api_db.server,
        api_db.name,
        demo_admin_password=PLACEHOLDERS["DEMO_ADMIN_PASSWORD"],
        allow_placeholder_secrets=True,
    )
    assert check_demo_passwords(settings)[Role.ADMIN] == PLACEHOLDERS["DEMO_ADMIN_PASSWORD"]


def test_placeholder_owner_password_is_refused(api_db: ApiTestDb) -> None:
    settings = setup_settings_for(
        api_db.server, api_db.name, postgres_password=PLACEHOLDERS["POSTGRES_PASSWORD"]
    )
    with pytest.raises(PlaceholderSecretError, match="POSTGRES_PASSWORD"):
        check_role_secrets(settings)


def test_placeholder_owner_password_is_allowed_with_the_ci_flag(api_db: ApiTestDb) -> None:
    settings = setup_settings_for(
        api_db.server,
        api_db.name,
        postgres_password=PLACEHOLDERS["POSTGRES_PASSWORD"],
        allow_placeholder_secrets=True,
    )
    check_role_secrets(settings)


def test_placeholder_role_password_is_refused(api_db: ApiTestDb) -> None:
    settings = setup_settings_for(
        api_db.server, api_db.name, coreops_app_password=PLACEHOLDERS["COREOPS_APP_PASSWORD"]
    )
    with pytest.raises(PlaceholderSecretError, match="COREOPS_APP_PASSWORD"):
        check_role_secrets(settings)
