"""Reading users. The API role can only read app.users and stamp last_login_at."""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import Connection, func, select, update

from coreops_api.app_tables import users
from coreops_api.auth.roles import Role


@dataclass(frozen=True)
class User:
    id: uuid.UUID
    email: str
    role: Role
    is_active: bool


@dataclass(frozen=True)
class UserListing:
    id: uuid.UUID
    email: str
    role: Role
    is_active: bool
    created_at: datetime
    last_login_at: datetime | None


def normalise_email(raw: str) -> str:
    return raw.strip().lower()


def get_user(conn: Connection, user_id: uuid.UUID) -> User | None:
    row = conn.execute(
        select(users.c.id, users.c.email, users.c.role, users.c.is_active).where(
            users.c.id == user_id
        )
    ).one_or_none()
    return User(row.id, row.email, Role(row.role), row.is_active) if row else None


def get_user_for_login(conn: Connection, email: str) -> tuple[User, str] | None:
    """The user and their password hash, by normalised email."""
    row = conn.execute(
        select(
            users.c.id, users.c.email, users.c.role, users.c.is_active, users.c.password_hash
        ).where(users.c.email == email)
    ).one_or_none()
    if row is None:
        return None
    return User(row.id, row.email, Role(row.role), row.is_active), row.password_hash


def stamp_last_login(conn: Connection, user_id: uuid.UUID) -> None:
    conn.execute(update(users).where(users.c.id == user_id).values(last_login_at=func.now()))


def list_users(conn: Connection) -> list[UserListing]:
    rows = conn.execute(
        select(
            users.c.id,
            users.c.email,
            users.c.role,
            users.c.is_active,
            users.c.created_at,
            users.c.last_login_at,
        ).order_by(users.c.email)
    ).all()
    return [
        UserListing(r.id, r.email, Role(r.role), r.is_active, r.created_at, r.last_login_at)
        for r in rows
    ]
