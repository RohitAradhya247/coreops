"""Login rate limiting, counted from the audit log."""

import psycopg
import pytest

from coreops_api.auth.roles import Role

from .conftest import ApiTestDb, add_user, new_client

PASSWORD = "an-extra-user-password"


def fail(client_ip: str, api_db: ApiTestDb, email: str, times: int) -> None:
    client = new_client(api_db, ip=client_ip)
    for _ in range(times):
        response = client.post("/v1/auth/login", data={"username": email, "password": "wrong!"})
        assert response.status_code == 401


def backdate_failures(api_db: ApiTestDb, email: str, minutes_ago: int, count: int) -> None:
    """Insert past failed logins (allowed: the audit log only refuses UPDATE/DELETE)."""
    with psycopg.connect(api_db.conninfo("migrator")) as conn:
        for _ in range(count):
            conn.execute(
                "INSERT INTO app.audit_log (occurred_at, request_id, event, user_email, method, "
                "route, status_code, duration_ms) VALUES (now() - make_interval(mins => %s), "
                "gen_random_uuid(), 'login_failed', %s, 'POST', '/v1/auth/login', 401, 1)",
                (minutes_ago, email),
            )


def test_sixth_attempt_is_refused_even_with_the_right_password(api_db: ApiTestDb) -> None:
    email = add_user(api_db, Role.ANALYST, PASSWORD)
    fail("203.0.113.1", api_db, email, 5)
    client = new_client(api_db, ip="203.0.113.2")  # another IP: the per-email limit applies
    response = client.post("/v1/auth/login", data={"username": email, "password": PASSWORD})
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "rate_limited"
    assert 1 <= int(response.headers["Retry-After"]) <= 15 * 60


def test_another_email_is_unaffected(api_db: ApiTestDb) -> None:
    locked = add_user(api_db, Role.ANALYST, PASSWORD)
    other = add_user(api_db, Role.ANALYST, PASSWORD)
    fail("203.0.113.3", api_db, locked, 5)
    client = new_client(api_db, ip="203.0.113.4")
    response = client.post("/v1/auth/login", data={"username": other, "password": PASSWORD})
    assert response.status_code == 200


def test_unknown_emails_are_limited_the_same_way(api_db: ApiTestDb) -> None:
    email = "no-such-user-ratelimit@coreops.example"
    fail("203.0.113.5", api_db, email, 5)
    client = new_client(api_db, ip="203.0.113.6")
    response = client.post("/v1/auth/login", data={"username": email, "password": "x" * 12})
    assert response.status_code == 429


def test_the_lockout_ends_when_the_failures_leave_the_window(api_db: ApiTestDb) -> None:
    email = add_user(api_db, Role.EXEC, PASSWORD)
    backdate_failures(api_db, email, minutes_ago=16, count=5)
    client = new_client(api_db, ip="203.0.113.7")
    assert (
        client.post("/v1/auth/login", data={"username": email, "password": PASSWORD}).status_code
        == 200
    )


def test_retry_after_counts_down_to_the_window_end(api_db: ApiTestDb) -> None:
    email = add_user(api_db, Role.EXEC, PASSWORD)
    backdate_failures(api_db, email, minutes_ago=14, count=5)
    client = new_client(api_db, ip="203.0.113.8")
    response = client.post("/v1/auth/login", data={"username": email, "password": PASSWORD})
    assert response.status_code == 429
    assert 1 <= int(response.headers["Retry-After"]) <= 61


def test_rate_limited_attempts_do_not_extend_the_lockout(api_db: ApiTestDb) -> None:
    email = add_user(api_db, Role.EXEC, PASSWORD)
    backdate_failures(api_db, email, minutes_ago=14, count=5)
    client = new_client(api_db, ip="203.0.113.9")
    for _ in range(3):
        client.post("/v1/auth/login", data={"username": email, "password": "wrong!"})
    with psycopg.connect(api_db.conninfo("owner")) as conn:
        events = conn.execute(
            "SELECT event, count(*) FROM app.audit_log WHERE user_email = %s GROUP BY 1 ORDER BY 1",
            (email,),
        ).fetchall()
    assert events == [("login_failed", 5), ("login_rate_limited", 3)]


@pytest.mark.parametrize("limit", [3])
def test_per_ip_limit_across_many_emails(api_db: ApiTestDb, limit: int) -> None:
    ip = "203.0.113.10"
    client = new_client(api_db, ip=ip, login_max_failures_per_ip=limit)
    for i in range(limit):
        response = client.post(
            "/v1/auth/login", data={"username": f"spray-{i}@coreops.example", "password": "x"}
        )
        assert response.status_code == 401
    email = add_user(api_db, Role.EXEC, PASSWORD)
    response = client.post("/v1/auth/login", data={"username": email, "password": PASSWORD})
    assert response.status_code == 429
    # The same user from another address is fine.
    other = new_client(api_db, ip="203.0.113.11", login_max_failures_per_ip=limit)
    assert (
        other.post("/v1/auth/login", data={"username": email, "password": PASSWORD}).status_code
        == 200
    )
