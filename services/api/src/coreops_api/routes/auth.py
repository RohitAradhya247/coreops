"""Login and "who am I". Login is the only data-free route that isn't behind a token."""

import uuid
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, Field
from sqlalchemy import Engine

from coreops_api.auth.deps import LOGIN_PATH, current_user, get_settings
from coreops_api.auth.passwords import verify_password
from coreops_api.auth.permissions import ROLE_PERMISSIONS, Permission
from coreops_api.auth.rate_limit import LoginLimits, seconds_until_allowed
from coreops_api.auth.roles import Role
from coreops_api.auth.tokens import create_access_token
from coreops_api.auth.users import User, get_user_for_login, normalise_email, stamp_last_login
from coreops_api.config import Settings
from coreops_api.db import get_engine
from coreops_api.errors import BEARER_CHALLENGE, ApiError, ErrorResponse
from coreops_api.request_context import client_ip

router = APIRouter(prefix="/v1/auth", tags=["auth"])

MAX_EMAIL_LENGTH = 254


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = Field(default="bearer", description="Always 'bearer'.")
    expires_in: int = Field(description="Seconds until the token expires.")
    role: Role


class MeResponse(BaseModel):
    id: uuid.UUID
    email: str
    role: Role
    permissions: list[Permission]


@router.post(
    LOGIN_PATH.removeprefix("/v1/auth"),
    summary="Log in with email and password; returns a 30-minute bearer token",
    responses={
        401: {"model": ErrorResponse, "description": "Wrong email or password"},
        429: {"model": ErrorResponse, "description": "Too many failed logins; see Retry-After"},
    },
)
def login(
    request: Request,
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    engine: Annotated[Engine, Depends(get_engine)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TokenResponse:
    """OAuth2 password form: `username` is the email. There is no refresh token: log in again
    when the token expires."""
    email = normalise_email(form.username)[:MAX_EMAIL_LENGTH]
    request.state.audit_email = email
    limits = LoginLimits(
        settings.login_max_failures_per_email,
        settings.login_max_failures_per_ip,
        timedelta(minutes=settings.login_window_minutes),
    )
    with engine.connect() as conn:
        wait = seconds_until_allowed(
            conn, email, client_ip(request, settings.trusted_proxy_list), limits
        )
    if wait is not None:
        request.state.audit_event = "login_rate_limited"
        raise ApiError(
            429,
            "rate_limited",
            "Too many failed logins. Try again later.",
            headers={"Retry-After": str(wait)},
        )

    with engine.begin() as conn:
        found = get_user_for_login(conn, email)
        # Always verify (against a dummy hash for unknown emails) so timing reveals nothing.
        password_ok = verify_password(found[1] if found else None, form.password)
        if found is None or not password_ok or not found[0].is_active:
            request.state.audit_event = "login_failed"
            raise ApiError(
                401, "invalid_credentials", "Incorrect email or password.", BEARER_CHALLENGE
            )
        user = found[0]
        stamp_last_login(conn, user.id)

    request.state.user = user
    request.state.audit_event = "login_succeeded"
    ttl = timedelta(minutes=settings.jwt_access_ttl_minutes)
    token = create_access_token(user.id, user.role, settings.jwt_secret.get_secret_value(), ttl)
    return TokenResponse(access_token=token, expires_in=int(ttl.total_seconds()), role=user.role)


@router.get(
    "/me",
    summary="The calling user and the permissions their role has",
    responses={401: {"model": ErrorResponse}},
)
def me(user: Annotated[User, Depends(current_user)]) -> MeResponse:
    return MeResponse(
        id=user.id,
        email=user.email,
        role=user.role,
        permissions=sorted(ROLE_PERMISSIONS[user.role]),
    )
