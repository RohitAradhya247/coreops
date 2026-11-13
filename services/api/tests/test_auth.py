"""Login, /auth/me and token revocation, against the test database."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import psycopg
import pytest
from fastapi.testclient import TestClient

from coreops_api.auth.roles import Role
from coreops_api.auth.tokens import create_access_token
from coreops_api.setup import demo_email

from .conftest import (
    ROLE_PASSWORDS,
    TEST_JWT_SECRET,
    ApiTestDb,
    add_user,
    bearer,
    login,
    new_client,
)


@pytest.mark.parametrize("role", list(Role))
def test_each_demo_user_logs_in_and_sees_its_role(client: TestClient, role: Role) -> None:
    response = client.post(
        "/v1/auth/login", data={"username": demo_email(role), "password": ROLE_PASSWORDS[role]}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer" and body["expires_in"] == 30 * 60
    me = client.get("/v1/auth/me", headers=bearer(body["access_token"]))
    assert me.status_code == 200
    assert me.json()["email"] == demo_email(role) and me.json()["role"] == role.value


def test_login_is_case_and_space_insensitive_on_email(client: TestClient) -> None:
    email = "  " + demo_email(Role.ANALYST).upper()
    assert login(client, email, ROLE_PASSWORDS[Role.ANALYST])


def test_wrong_password_and_unknown_email_get_the_same_answer(api_db: ApiTestDb) -> None:
    client = new_client(api_db, ip="198.51.100.21")
    wrong = client.post(
        "/v1/auth/login", data={"username": demo_email(Role.EXEC), "password": "wrong-password!"}
    )
    unknown = client.post(
        "/v1/auth/login", data={"username": "nobody@coreops.example", "password": "whatever-123"}
    )
    assert wrong.status_code == unknown.status_code == 401
    assert (
        wrong.json()["error"]["code"] == unknown.json()["error"]["code"] == ("invalid_credentials")
    )
    assert wrong.json()["error"]["message"] == unknown.json()["error"]["message"]
    assert wrong.headers["WWW-Authenticate"] == "Bearer"


def test_login_form_errors_do_not_echo_the_password(client: TestClient) -> None:
    response = client.post("/v1/auth/login", data={"password": "secret-value-xyz"})
    assert response.status_code == 422
    assert "secret-value-xyz" not in response.text


@pytest.mark.parametrize(
    ("headers", "code"),
    [
        ({}, "missing_token"),
        ({"Authorization": "Basic abc"}, "missing_token"),
        ({"Authorization": "Bearer not-a-jwt"}, "invalid_token"),
    ],
)
def test_requests_without_a_valid_token_get_401(
    client: TestClient, headers: dict[str, str], code: str
) -> None:
    response = client.get("/v1/auth/me", headers=headers)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == code
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_token_signed_with_another_secret_is_refused(api_db: ApiTestDb) -> None:
    other = new_client(api_db, jwt_secret="a-completely-different-secret-32-bytes!!")
    token = login(other, demo_email(Role.ADMIN), ROLE_PASSWORDS[Role.ADMIN])
    response = new_client(api_db).get("/v1/auth/me", headers=bearer(token))
    assert response.status_code == 401 and response.json()["error"]["code"] == "invalid_token"


def test_expired_token_is_refused(client: TestClient) -> None:
    token = login(client, demo_email(Role.EXEC), ROLE_PASSWORDS[Role.EXEC])
    me = client.get("/v1/auth/me", headers=bearer(token)).json()
    stale = create_access_token(
        UUID(me["id"]),
        Role.EXEC,
        TEST_JWT_SECRET,
        timedelta(minutes=30),
        now=datetime.now(UTC) - timedelta(minutes=31),
    )
    response = client.get("/v1/auth/me", headers=bearer(stale))
    assert response.status_code == 401 and response.json()["error"]["code"] == "token_expired"


def test_deactivated_user_is_cut_off_at_once(api_db: ApiTestDb, client: TestClient) -> None:
    email = add_user(api_db, Role.ANALYST)
    token = login(client, email, "an-extra-user-password")
    assert client.get("/v1/auth/me", headers=bearer(token)).status_code == 200
    with psycopg.connect(api_db.conninfo("migrator")) as conn:
        conn.execute("UPDATE app.users SET is_active = false WHERE email = %s", (email,))
    assert client.get("/v1/auth/me", headers=bearer(token)).status_code == 401
    # ...and can't log in again either.
    again = client.post(
        "/v1/auth/login", data={"username": email, "password": "an-extra-user-password"}
    )
    assert again.status_code == 401


def test_token_is_refused_after_the_users_role_changes(
    api_db: ApiTestDb, client: TestClient
) -> None:
    email = add_user(api_db, Role.EXEC)
    token = login(client, email, "an-extra-user-password")
    with psycopg.connect(api_db.conninfo("migrator")) as conn:
        conn.execute("UPDATE app.users SET role = 'admin' WHERE email = %s", (email,))
    response = client.get("/v1/auth/me", headers=bearer(token))
    assert response.status_code == 401 and response.json()["error"]["code"] == "invalid_token"


def test_successful_login_stamps_last_login(api_db: ApiTestDb, client: TestClient) -> None:
    email = add_user(api_db, Role.SUPPORT)
    login(client, email, "an-extra-user-password")
    with psycopg.connect(api_db.conninfo("owner")) as conn:
        row = conn.execute(
            "SELECT last_login_at FROM app.users WHERE email = %s", (email,)
        ).fetchone()
    assert row is not None and row[0] is not None
