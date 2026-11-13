"""Admin endpoints: the audit log and the user list."""

from fastapi.testclient import TestClient

from coreops_api.auth.roles import Role
from coreops_api.setup import demo_email

from .conftest import bearer


def test_audit_log_newest_first_with_filters(client: TestClient, tokens: dict[Role, str]) -> None:
    marker = client.get("/v1/meta/as-of", headers=bearer(tokens[Role.EXEC]))
    response = client.get(
        "/v1/admin/audit-log",
        params={"user_email": demo_email(Role.EXEC), "route": "/v1/meta/as-of", "limit": 5},
        headers=bearer(tokens[Role.ADMIN]),
    )
    assert response.status_code == 200
    rows = response.json()["data"]
    assert rows[0]["request_id"] == marker.headers["X-Request-ID"]
    assert all(r["user_email"] == demo_email(Role.EXEC) for r in rows)
    assert [r["id"] for r in rows] == sorted((r["id"] for r in rows), reverse=True)


def test_reading_the_audit_log_is_itself_audited(
    client: TestClient, tokens: dict[Role, str]
) -> None:
    first = client.get("/v1/admin/audit-log", headers=bearer(tokens[Role.ADMIN]))
    second = client.get(
        "/v1/admin/audit-log",
        params={"route": "/v1/admin/audit-log"},
        headers=bearer(tokens[Role.ADMIN]),
    )
    ids = [r["request_id"] for r in second.json()["data"]]
    assert first.headers["X-Request-ID"] in ids


def test_users_list_never_includes_hashes(client: TestClient, tokens: dict[Role, str]) -> None:
    response = client.get("/v1/admin/users", headers=bearer(tokens[Role.ADMIN]))
    assert response.status_code == 200
    emails = {u["email"] for u in response.json()}
    assert {demo_email(r) for r in Role} <= emails
    assert "argon2" not in response.text and "password" not in response.text
