"""The audit log: one row per request, the right fields, no secrets, fail closed."""

import uuid

import pytest
from fastapi.testclient import TestClient

from coreops_api import request_context
from coreops_api.auth.roles import Role
from coreops_api.main import create_app
from coreops_api.setup import demo_email
from coreops_core.testing import TEST_ROLE_NAMES, TEST_ROLE_PASSWORDS

from .conftest import (
    ROLE_PASSWORDS,
    ApiTestDb,
    audit_rows,
    bearer,
    build_settings,
    login,
    new_client,
)


def rows_for(api_db: ApiTestDb, response_request_id: str) -> list[dict[str, object]]:
    return audit_rows(api_db, "request_id = %s", (uuid.UUID(response_request_id),))


def test_authenticated_request_writes_one_row(
    api_db: ApiTestDb, client: TestClient, tokens: dict[Role, str]
) -> None:
    response = client.get(
        "/v1/auth/me?probe=1",
        headers={**bearer(tokens[Role.SUPPORT]), "User-Agent": "audit-test/1.0"},
    )
    rows = rows_for(api_db, response.headers["X-Request-ID"])
    assert len(rows) == 1
    row = rows[0]
    assert row["event"] == "api_request"
    assert row["user_email"] == demo_email(Role.SUPPORT) and row["role"] == "support"
    assert row["method"] == "GET" and row["route"] == "/v1/auth/me"
    assert row["status_code"] == 200
    assert row["query_params"] == {"probe": "1"}
    assert str(row["client_ip"]) == "198.51.100.7"
    assert row["user_agent"] == "audit-test/1.0"


def test_login_success_and_failure_are_recorded(api_db: ApiTestDb) -> None:
    client = new_client(api_db, ip="198.51.100.31")
    ok = client.post(
        "/v1/auth/login",
        data={"username": demo_email(Role.EXEC), "password": ROLE_PASSWORDS[Role.EXEC]},
    )
    bad = client.post(
        "/v1/auth/login", data={"username": demo_email(Role.EXEC), "password": "nope-nope-nope"}
    )
    [ok_row] = rows_for(api_db, ok.headers["X-Request-ID"])
    [bad_row] = rows_for(api_db, bad.headers["X-Request-ID"])
    assert (ok_row["event"], ok_row["role"], ok_row["status_code"]) == (
        "login_succeeded",
        "exec",
        200,
    )
    assert (bad_row["event"], bad_row["user_email"], bad_row["user_id"]) == (
        "login_failed",
        demo_email(Role.EXEC),
        None,
    )


def test_missing_token_is_recorded_as_auth_failed(api_db: ApiTestDb, client: TestClient) -> None:
    response = client.get("/v1/auth/me")
    [row] = rows_for(api_db, response.headers["X-Request-ID"])
    assert (row["event"], row["status_code"], row["user_id"]) == ("auth_failed", 401, None)


def test_no_token_or_password_is_ever_stored(api_db: ApiTestDb) -> None:
    client = new_client(api_db, ip="198.51.100.32")
    password = ROLE_PASSWORDS[Role.ADMIN]
    token = login(client, demo_email(Role.ADMIN), password)
    client.get("/v1/auth/me", headers=bearer(token))
    client.post(
        "/v1/auth/login", data={"username": demo_email(Role.ADMIN), "password": "typo-pw-1"}
    )
    leaks = audit_rows(
        api_db,
        "audit_log::text LIKE %s OR audit_log::text LIKE %s OR audit_log::text LIKE %s",
        (f"%{token}%", f"%{password}%", "%typo-pw-1%"),
    )
    assert leaks == []


def test_health_and_docs_are_not_audited(api_db: ApiTestDb, client: TestClient) -> None:
    ids = [client.get(path).headers["X-Request-ID"] for path in ("/health", "/openapi.json")]
    for request_id in ids:
        assert rows_for(api_db, request_id) == []


def test_unknown_route_is_recorded_with_its_path(api_db: ApiTestDb, client: TestClient) -> None:
    response = client.get("/v1/no-such-thing")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
    [row] = rows_for(api_db, response.headers["X-Request-ID"])
    assert row["route"] == "/v1/no-such-thing"


def test_incoming_request_id_is_reused(client: TestClient) -> None:
    rid = str(uuid.uuid4())
    assert client.get("/health", headers={"X-Request-ID": rid}).headers["X-Request-ID"] == rid
    other = client.get("/health", headers={"X-Request-ID": "not-a-uuid"}).headers["X-Request-ID"]
    assert other != "not-a-uuid" and uuid.UUID(other)


def test_failed_audit_write_returns_503_and_no_data(
    api_db: ApiTestDb, tokens: dict[Role, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_: object) -> None:
        raise RuntimeError("audit store down")

    monkeypatch.setattr(request_context, "write_audit", broken)
    response = new_client(api_db).get("/v1/auth/me", headers=bearer(tokens[Role.ADMIN]))
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "audit_unavailable"
    assert demo_email(Role.ADMIN) not in response.text


def test_database_refusing_the_audit_insert_returns_503(api_db: ApiTestDb) -> None:
    """A role without INSERT on the audit log (a chat login) can't serve anything."""
    url = api_db.server.url(
        api_db.name, TEST_ROLE_NAMES.chat_analyst, TEST_ROLE_PASSWORDS.chat_analyst
    )
    response = TestClient(create_app(build_settings(database_url=url))).get("/v1/auth/me")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "audit_unavailable"
