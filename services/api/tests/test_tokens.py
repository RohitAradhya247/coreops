"""Unit tests for JWT creation and verification (no database)."""

import json
import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest

from coreops_api.auth.roles import Role
from coreops_api.auth.tokens import (
    AUDIENCE,
    ISSUER,
    TokenError,
    create_access_token,
    decode_access_token,
)

SECRET = "unit-test-secret-that-is-at-least-32-bytes-long"
USER = uuid.uuid4()


def good_claims(**overrides: object) -> dict[str, object]:
    now = datetime.now(UTC)
    claims: dict[str, object] = {
        "sub": str(USER),
        "role": "analyst",
        "iat": now,
        "exp": now + timedelta(minutes=5),
        "jti": "x",
        "iss": ISSUER,
        "aud": AUDIENCE,
    }
    claims.update(overrides)
    return claims


def test_round_trip() -> None:
    token = create_access_token(USER, Role.ANALYST, SECRET, timedelta(minutes=30))
    claims = decode_access_token(token, SECRET)
    assert claims.user_id == USER and claims.role is Role.ANALYST


def test_expired_token() -> None:
    issued = datetime.now(UTC) - timedelta(hours=1)
    token = create_access_token(USER, Role.EXEC, SECRET, timedelta(minutes=30), now=issued)
    with pytest.raises(TokenError) as excinfo:
        decode_access_token(token, SECRET)
    assert excinfo.value.code == "token_expired"


@pytest.mark.parametrize(
    "token",
    [
        pytest.param(
            jwt.encode(good_claims(), "another-secret-also-32-bytes-long!!"), id="bad-sig"
        ),
        pytest.param(jwt.encode(good_claims(), None, algorithm="none"), id="alg-none"),
        pytest.param(jwt.encode(good_claims(aud="someone-else"), SECRET), id="wrong-aud"),
        pytest.param(jwt.encode(good_claims(iss="someone-else"), SECRET), id="wrong-iss"),
        pytest.param(jwt.encode(good_claims(role="superuser"), SECRET), id="unknown-role"),
        pytest.param(jwt.encode(good_claims(sub="not-a-uuid"), SECRET), id="bad-sub"),
        pytest.param(
            jwt.encode({k: v for k, v in good_claims().items() if k != "jti"}, SECRET),
            id="missing-jti",
        ),
        pytest.param("not.a.token", id="garbage"),
    ],
)
def test_invalid_tokens_are_refused(token: str) -> None:
    with pytest.raises(TokenError) as excinfo:
        decode_access_token(token, SECRET)
    assert excinfo.value.code == "invalid_token"


def test_tampered_role_breaks_the_signature() -> None:
    token = create_access_token(USER, Role.SUPPORT, SECRET, timedelta(minutes=30))
    header, _, signature = token.split(".")
    forged_payload = jwt.utils.base64url_encode(
        json.dumps(good_claims(role="admin"), default=str).encode()
    ).decode()
    with pytest.raises(TokenError):
        decode_access_token(f"{header}.{forged_payload}.{signature}", SECRET)
