"""Connection pool behaviour under concurrency (docs/plans/phase-4.5.md, checkpoint review).

Phase 4.5 found that a mart request kept its read connection checked out until after the
response was sent, while the audit middleware waited for a second connection. Enough
concurrent requests then held every pooled connection while each waited for one more, and the
audit writes timed out (503/500). These tests run more concurrent requests than the pool has
connections, so that pattern fails here.
"""

import asyncio
import uuid

import httpx
import pytest

from coreops_api.auth.roles import Role
from coreops_api.main import create_app

from .conftest import ApiTestDb, audit_rows, bearer, build_settings

POOL_TIMEOUT = float(__import__("os").environ.get("POOL_TEST_TIMEOUT", "5"))

# The Overview page's API calls for a sales role (apps/web/src/app/(app)/overview).
OVERVIEW_CALLS = [
    ("/v1/sales/daily", {"window": "core", "grain": "month"}),
    ("/v1/sales/daily", {"window": "core", "grain": "month", "date_to": "2018-05-21"}),
    ("/v1/sales/daily", {"window": "core", "grain": "month", "date_from": "2017-01-01"}),
    ("/v1/deliveries/summary", {"group_by": "none"}),
    ("/v1/deliveries/summary", {"group_by": "none", "date_to": "2018-04-02"}),
    ("/v1/deliveries/summary", {"group_by": "month"}),
    ("/v1/reviews/summary", {"group_by": "none"}),
    ("/v1/reviews/summary", {"group_by": "none", "date_to": "2018-04-02"}),
    ("/v1/reviews/summary", {"group_by": "month"}),
    ("/v1/sales/by-category-state", {"window": "core", "group_by": "customer_state"}),
    ("/v1/meta/as-of", {}),
]


async def load_overview_concurrently(
    api_db: ApiTestDb, tokens: dict[Role, str], sessions: int, marker: str, **pool: object
) -> list[int]:
    app = create_app(build_settings(database_url=api_db.app_url, **pool))
    transport = httpx.ASGITransport(app=app, client=("198.51.100.40", 40000))
    headers = {**bearer(tokens[Role.ANALYST]), "User-Agent": marker}
    async with httpx.AsyncClient(transport=transport, base_url="http://api") as client:
        calls = [
            client.get(path, params=params, headers=headers)
            for _ in range(sessions)
            for path, params in OVERVIEW_CALLS
        ]
        responses = await asyncio.gather(*calls)
    return [r.status_code for r in responses]


@pytest.mark.parametrize(("pool_size", "max_overflow"), [(2, 0), (5, 10)])
def test_overview_loads_concurrently_from_several_sessions(
    api_db: ApiTestDb, tokens: dict[Role, str], pool_size: int, max_overflow: int
) -> None:
    """Four sessions open Overview at once: 44 requests on a pool of 2, then the default 15."""
    marker = f"pool-test-{uuid.uuid4().hex}"
    statuses = asyncio.run(
        load_overview_concurrently(
            api_db,
            tokens,
            sessions=4,
            marker=marker,
            db_pool_size=pool_size,
            db_max_overflow=max_overflow,
            db_pool_timeout_seconds=POOL_TIMEOUT,
        )
    )
    assert statuses == [200] * len(statuses)
    # Every request was audited: no audit write gave up waiting for a connection.
    assert len(audit_rows(api_db, "user_agent = %s", (marker,))) == len(statuses)
