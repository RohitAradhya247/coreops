"""Unpaged endpoints refuse results over MAX_UNPAGED_ROWS with 422 too_many_rows.

The fixture's sales by category x month, all windows, is 8 rows (see mart_fixture.py), so the
cap is lowered around that number instead of building 1,000+ rows.
"""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from coreops_api.auth.roles import Role
from coreops_api.marts import query

from .conftest import bearer

CATEGORY_MONTH = {"group_by": "category_month", "window": "all"}


def get(client: TestClient, tokens: dict[Role, str], path: str, params: dict[str, str]) -> Any:
    return client.get(path, params=params, headers=bearer(tokens[Role.ANALYST]))


def test_the_cap_is_1000() -> None:
    assert query.MAX_UNPAGED_ROWS == 1000


def test_exactly_at_the_cap_is_returned(
    client: TestClient, tokens: dict[Role, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(query, "MAX_UNPAGED_ROWS", 8)
    response = get(client, tokens, "/v1/sales/by-category-state", CATEGORY_MONTH)
    assert response.status_code == 200
    assert len(response.json()["data"]) == 8


def test_one_row_over_the_cap_is_a_422_asking_to_narrow(
    client: TestClient, tokens: dict[Role, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(query, "MAX_UNPAGED_ROWS", 7)
    response = get(client, tokens, "/v1/sales/by-category-state", CATEGORY_MONTH)
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "too_many_rows"
    assert "8 rows" in error["message"] and "date_from" in error["message"]


def test_a_narrower_filter_gets_under_the_cap(
    client: TestClient, tokens: dict[Role, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(query, "MAX_UNPAGED_ROWS", 7)
    narrowed = {**CATEGORY_MONTH, "date_from": "2018-01-01"}
    response = get(client, tokens, "/v1/sales/by-category-state", narrowed)
    assert response.status_code == 200
    assert len(response.json()["data"]) == 4  # bed 2018-07, toys 2018-07, 2018-08, 2018-09


@pytest.mark.parametrize(
    ("path", "params"),
    [
        ("/v1/sales/daily", {"window": "all"}),
        ("/v1/deliveries/summary", {"group_by": "month"}),
        ("/v1/reviews/summary", {"group_by": "month"}),
    ],
)
def test_every_unpaged_endpoint_is_capped(
    client: TestClient,
    tokens: dict[Role, str],
    monkeypatch: pytest.MonkeyPatch,
    path: str,
    params: dict[str, str],
) -> None:
    monkeypatch.setattr(query, "MAX_UNPAGED_ROWS", 1)
    response = get(client, tokens, path, params)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "too_many_rows"
