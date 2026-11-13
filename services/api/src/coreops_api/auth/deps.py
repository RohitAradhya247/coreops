"""FastAPI dependencies: who is calling, and may they use this route?

Every data route declares `Depends(require(Permission.X))`. A test walks the app's routes and
fails on any route (other than health, login and docs) that has no `require`, so a new endpoint
can't ship unprotected by accident.
"""

from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import Engine

from coreops_api.auth.permissions import Permission, has_permission
from coreops_api.auth.tokens import TokenError, decode_access_token
from coreops_api.auth.users import User, get_user
from coreops_api.config import Settings
from coreops_api.db import get_engine
from coreops_api.errors import ApiError, unauthorized

LOGIN_PATH = "/v1/auth/login"

# auto_error=False: a missing token becomes our own 401 shape, not FastAPI's default.
bearer_scheme = OAuth2PasswordBearer(tokenUrl=LOGIN_PATH, auto_error=False)


def get_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def current_user(
    request: Request,
    token: Annotated[str | None, Depends(bearer_scheme)],
    engine: Annotated[Engine, Depends(get_engine)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> User:
    """The calling user, re-read from the database on every request.

    A deactivated user, or a token whose role no longer matches the user's role, is refused at
    once: that is how access is revoked without a token blocklist.
    """
    if not token:
        raise unauthorized("missing_token", "Log in and send the token as a Bearer header.")
    try:
        claims = decode_access_token(token, settings.jwt_secret.get_secret_value())
    except TokenError as exc:
        message = "The token has expired." if exc.code == "token_expired" else "Invalid token."
        raise unauthorized(exc.code, message) from exc
    with engine.connect() as conn:
        user = get_user(conn, claims.user_id)
    if user is None or not user.is_active or user.role != claims.role:
        raise unauthorized("invalid_token", "This token is no longer valid. Log in again.")
    request.state.user = user
    return user


class require:  # noqa: N801  (used like a function: Depends(require(...)))
    """Dependency factory: the caller must hold `permission`. Returns the user."""

    def __init__(self, permission: Permission) -> None:
        self.permission = permission

    def __call__(self, user: Annotated[User, Depends(current_user)]) -> User:
        if not has_permission(user.role, self.permission):
            raise ApiError(
                403,
                "forbidden",
                f"The {user.role.value} role does not have {self.permission.value}.",
            )
        return user
