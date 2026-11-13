"""Login rate limiting, counted from the audit log (so it holds across API replicas).

A login is refused (429) while there are at least `max_failures` failed logins for the same email,
or from the same client IP, within the window. Refused attempts are logged as
`login_rate_limited`, not `login_failed`, so they don't extend the lockout: it ends on its own
once the oldest counted failure leaves the window.

Trade-off (accepted at plan approval): anyone who knows an email can lock it for one window by
failing logins on purpose. The per-IP limit softens that from a single client, not from many.
"""

from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import ColumnElement, Connection, func, select

from coreops_api.app_tables import audit_log


@dataclass(frozen=True)
class LoginLimits:
    max_failures_per_email: int
    max_failures_per_ip: int
    window: timedelta


def _seconds_until_allowed(
    conn: Connection, matches: ColumnElement[bool], max_failures: int, window: timedelta
) -> int | None:
    """None if allowed. Otherwise seconds until the max-th most recent failure leaves the window."""
    nth_latest = conn.execute(
        select(audit_log.c.occurred_at)
        .where(audit_log.c.event == "login_failed")
        .where(matches)
        .where(audit_log.c.occurred_at > func.now() - window)
        .order_by(audit_log.c.occurred_at.desc())
        .offset(max_failures - 1)
        .limit(1)
    ).scalar_one_or_none()
    if nth_latest is None:
        return None
    remaining = conn.execute(
        select(func.extract("epoch", nth_latest + window - func.now()))
    ).scalar_one()
    return max(1, int(float(remaining)) + 1)


def seconds_until_allowed(
    conn: Connection, email: str, client_ip: str | None, limits: LoginLimits
) -> int | None:
    waits = [
        _seconds_until_allowed(
            conn, audit_log.c.user_email == email, limits.max_failures_per_email, limits.window
        )
    ]
    if client_ip is not None:
        waits.append(
            _seconds_until_allowed(
                conn, audit_log.c.client_ip == client_ip, limits.max_failures_per_ip, limits.window
            )
        )
    blocked = [w for w in waits if w is not None]
    return max(blocked) if blocked else None
