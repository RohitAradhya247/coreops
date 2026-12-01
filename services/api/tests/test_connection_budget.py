"""The startup check that the API's connections fit Postgres's limits."""

import pytest
from sqlalchemy import create_engine

from coreops_api.connection_budget import (
    Budget,
    budget_problems,
    check_connection_budget,
    read_budget,
)

from .conftest import ApiTestDb

FITS = Budget(
    pool_size=5,
    max_overflow=10,
    chat_in_flight=5,
    headroom=10,
    max_connections=100,
    reserved=3,
    app_limit=-1,
    chat_limits=15,
)


def test_the_default_budget_fits_postgres_defaults() -> None:
    assert FITS.app_connections == 20
    assert FITS.total == 45
    assert budget_problems(FITS) == []


def test_too_big_a_pool_for_max_connections_is_named() -> None:
    big = Budget(**{**FITS.__dict__, "pool_size": 50, "max_overflow": 50})
    (problem,) = budget_problems(big)
    assert "need 130 connections" in problem
    assert "Postgres allows 97" in problem
    with pytest.raises(RuntimeError, match="Connection budget exceeded"):
        check_connection_budget(big)


def test_the_app_roles_own_limit_is_respected() -> None:
    capped = Budget(**{**FITS.__dict__, "app_limit": 12})
    (problem,) = budget_problems(capped)
    assert "may open 20 connections" in problem
    assert "its role allows 12" in problem


def test_reads_the_real_limits(api_db: ApiTestDb) -> None:
    engine = create_engine(api_db.app_url)
    try:
        budget = read_budget(
            engine,
            pool_size=5,
            max_overflow=10,
            chat_in_flight=5,
            headroom=10,
            chat_roles=[
                "coreops_test_chat_exec",
                "coreops_test_chat_support",
                "coreops_test_chat_analyst",
            ],
        )
    finally:
        engine.dispose()
    assert budget.max_connections >= 20
    assert budget.reserved >= 0
    # The test chat roles are created with a limit of 5 each (Phase 4).
    assert budget.chat_limits == 15
    assert budget_problems(budget) == []
