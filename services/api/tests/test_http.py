"""Error shape, security headers and CORS."""

from fastapi.testclient import TestClient

from .conftest import ApiTestDb, new_client


def test_error_shape_has_code_message_and_request_id(client: TestClient) -> None:
    response = client.get("/v1/auth/me")
    error = response.json()["error"]
    assert set(error) == {"code", "message", "request_id"}
    assert error["request_id"] == response.headers["X-Request-ID"]


def test_security_headers_on_every_response(client: TestClient) -> None:
    for path in ("/health", "/v1/auth/me"):
        headers = client.get(path).headers
        assert headers["X-Content-Type-Options"] == "nosniff"
        assert headers["Referrer-Policy"] == "no-referrer"
    assert client.get("/v1/auth/me").headers["Cache-Control"] == "no-store"


def test_cors_allows_the_configured_origin_only(client: TestClient) -> None:
    allowed = client.get("/health", headers={"Origin": "http://localhost:3001"})
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:3001"
    other = client.get("/health", headers={"Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in other.headers


def test_cors_preflight_for_login(client: TestClient) -> None:
    response = client.options(
        "/v1/auth/login",
        headers={
            "Origin": "http://localhost:3001",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Content-Type",
        },
    )
    assert response.status_code == 200
    assert "POST" in response.headers["access-control-allow-methods"]
    assert "access-control-allow-credentials" not in response.headers


def test_cors_headers_on_error_responses(client: TestClient) -> None:
    response = client.get("/v1/auth/me", headers={"Origin": "http://localhost:3001"})
    assert response.status_code == 401
    assert response.headers["access-control-allow-origin"] == "http://localhost:3001"


def test_docs_can_be_turned_off(api_db: ApiTestDb) -> None:
    client = new_client(api_db, api_docs_enabled=False)
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404
