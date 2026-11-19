"""Contract tests against REAL dbt-built marts (marker `contract`; skipped without the env vars).

    COREOPS_CONTRACT_DATABASE_URL  the API role (coreops_app) on a database with built marts,
                                   migrated and seeded
    DEMO_ADMIN_PASSWORD            to log in as admin@coreops.example

CI runs this in the Data pipeline job right after `dbt build` on the fixtures. Locally:
make contract-test (after make dbt-build and make api-setup).

1. The declared mart tables (coreops_api.marts.tables) match information_schema exactly.
2. Every GET endpoint, and every summary grouping and sales grain, answers 200 as the real role
   (category_month narrowed to 2018, since unfiltered it is over the row cap on the real data).
"""

import os
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Integer,
    Numeric,
    Text,
    create_engine,
    text,
)
from sqlalchemy.types import TypeEngine

from coreops_api.main import create_app
from coreops_api.marts.tables import metadata

from .conftest import bearer, build_settings
from .test_role_matrix import EXPECTED

pytestmark = pytest.mark.contract

URL = os.environ.get("COREOPS_CONTRACT_DATABASE_URL")
ADMIN_PASSWORD = os.environ.get("DEMO_ADMIN_PASSWORD")
needs_db = pytest.mark.skipif(
    not (URL and ADMIN_PASSWORD),
    reason="set COREOPS_CONTRACT_DATABASE_URL and DEMO_ADMIN_PASSWORD (CI pipeline job does)",
)

VARIANTS: list[tuple[str, dict[str, str]]] = [
    *[("/v1/deliveries/summary", {"group_by": g}) for g in
      ("none", "customer_state", "seller_state", "route", "month")],
    *[("/v1/reviews/summary", {"group_by": g}) for g in ("none", "customer_state", "month")],
    *[("/v1/sales/daily", {"grain": g}) for g in ("day", "week", "month")],
    *[("/v1/sales/by-category-state", {"group_by": g}) for g in
      ("category", "customer_state", "month", "state_month")],
    # Unfiltered, category_month is over the 1,000-row cap on the real data (1,245 core rows).
    ("/v1/sales/by-category-state", {"group_by": "category_month", "date_from": "2018-01-01"}),
    ("/v1/orders", {"window": "all", "sort": "-gmv_brl"}),
    ("/v1/deliveries", {"maturity": "all", "sort": "-delivery_days"}),
    ("/v1/reviews", {"maturity": "not_mature", "has_comment": "true"}),
]  # fmt: skip


def information_schema_type(column_type: TypeEngine[Any]) -> tuple[str, int | None, int | None]:
    if isinstance(column_type, Numeric):
        return ("numeric", column_type.precision, column_type.scale)
    names = {
        Text: "text",
        Date: "date",
        BigInteger: "bigint",
        Integer: "integer",
        Boolean: "boolean",
        DateTime: "timestamp without time zone",
    }
    for kind, name in names.items():
        if type(column_type) is kind:
            return (name, None, None)
    raise AssertionError(f"unmapped type {column_type!r}")


@needs_db
def test_declared_marts_match_information_schema() -> None:
    assert URL
    engine = create_engine(URL)
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT table_name, column_name, data_type, numeric_precision, numeric_scale "
                "FROM information_schema.columns WHERE table_schema = 'marts' "
                "ORDER BY table_name, ordinal_position"
            )
        ).all()
    engine.dispose()
    actual: dict[str, list[tuple[Any, ...]]] = {}
    for table, column, dtype, precision, scale in rows:
        if dtype != "numeric":
            precision = scale = None  # integers report precision too; only numeric's matters
        actual.setdefault(table, []).append((column, dtype, precision, scale))
    declared = {
        table.name: [(c.name, *information_schema_type(c.type)) for c in table.columns]
        for table in metadata.sorted_tables
    }
    assert declared == actual


@pytest.fixture(scope="module")
def admin_client() -> tuple[TestClient, dict[str, str]]:
    assert URL and ADMIN_PASSWORD
    client = TestClient(create_app(build_settings(database_url=URL)))
    response = client.post(
        "/v1/auth/login", data={"username": "admin@coreops.example", "password": ADMIN_PASSWORD}
    )
    assert response.status_code == 200, response.text
    return client, bearer(response.json()["access_token"])


def sample_ids(client: TestClient, headers: dict[str, str]) -> dict[str, str]:
    def first(path: str, field: str) -> str:
        data = client.get(path, params={"limit": 1}, headers=headers).json()["data"]
        value: str = data[0][field]
        return value

    return {
        "order_id": first("/v1/orders?window=all", "order_id"),
        "customer_unique_id": first("/v1/customers", "customer_unique_id"),
        "seller_id": first("/v1/sellers", "seller_id"),
        "slug": document_slug(client, headers) or UNINDEXED_SLUG,
    }


# CI's pipeline job migrates the rag schema but doesn't index documents (that needs the embedding
# model), so /v1/docs can be empty there. Then /v1/docs/{slug} is checked with this slug instead,
# which must answer 404 not_found: the route and its query still run against the real schema.
UNINDEXED_SLUG = "no-such-document"


def document_slug(client: TestClient, headers: dict[str, str]) -> str | None:
    response = client.get("/v1/docs", headers=headers)
    assert response.status_code == 200, response.text
    docs = response.json()["data"]
    return str(docs[0]["slug"]) if docs else None


def expected_status(path: str) -> int:
    return 404 if path.endswith(f"/v1/docs/{UNINDEXED_SLUG}") else 200


@needs_db
def test_every_endpoint_answers_on_real_marts(
    admin_client: tuple[TestClient, dict[str, str]],
) -> None:
    client, headers = admin_client
    ids = sample_ids(client, headers)
    calls: list[tuple[str, dict[str, str]]] = [
        (path.format(**ids), {}) for (method, path) in EXPECTED if method == "GET"
    ]
    for path, params in [*calls, *VARIANTS]:
        response = client.get(path, params=params, headers=headers)
        status = expected_status(path)
        assert response.status_code == status, f"{path} {params}: {response.text[:300]}"
        if status == 404:
            assert response.json()["error"]["code"] == "not_found"
