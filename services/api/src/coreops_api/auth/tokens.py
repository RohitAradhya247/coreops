"""JWT access tokens: HS256, 30 minutes by default, no refresh token (approved 2026-11-13)."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt

from coreops_api.auth.roles import Role

ALGORITHM = "HS256"
ISSUER = "coreops-api"
AUDIENCE = "coreops-web"
REQUIRED_CLAIMS = ["sub", "role", "iat", "exp", "jti", "iss", "aud"]


@dataclass(frozen=True)
class TokenClaims:
    user_id: uuid.UUID
    role: Role
    expires_at: datetime


class TokenError(Exception):
    """The token can't be used. `code` is safe to show the client."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def create_access_token(
    user_id: uuid.UUID, role: Role, secret: str, ttl: timedelta, now: datetime | None = None
) -> str:
    issued = now or datetime.now(UTC)
    claims = {
        "sub": str(user_id),
        "role": role.value,
        "iat": issued,
        "exp": issued + ttl,
        "jti": uuid.uuid4().hex,
        "iss": ISSUER,
        "aud": AUDIENCE,
    }
    return jwt.encode(claims, secret, algorithm=ALGORITHM)


def decode_access_token(token: str, secret: str) -> TokenClaims:
    """Verify signature, algorithm, issuer, audience, expiry and that every claim is present."""
    try:
        claims = jwt.decode(
            token,
            secret,
            algorithms=[ALGORITHM],  # pinned: "none" or any other algorithm is refused
            audience=AUDIENCE,
            issuer=ISSUER,
            options={"require": REQUIRED_CLAIMS},
        )
    except jwt.ExpiredSignatureError as exc:
        raise TokenError("token_expired") from exc
    except jwt.InvalidTokenError as exc:
        raise TokenError("invalid_token") from exc
    try:
        return TokenClaims(
            user_id=uuid.UUID(str(claims["sub"])),
            role=Role(claims["role"]),
            expires_at=datetime.fromtimestamp(int(claims["exp"]), UTC),
        )
    except (ValueError, TypeError) as exc:
        raise TokenError("invalid_token") from exc
