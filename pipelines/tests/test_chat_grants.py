"""The chat logins' column grants, enforced by Postgres (TEST_DATABASE_URL).

Every chat view is created here with the catalog's columns (as dbt would, owned by the dbt role),
the grants are applied, and then every column is read as every scope: granted columns must work
and every other column must be refused by the database itself (docs/plans/phase-4.md, section 1).
"""

from collections.abc import Iterator

import psycopg
import pytest
from psycopg import errors, sql

from coreops_core.chat_access import CHAT_SCHEMA, VIEWS, Scope, grant_statements, visible_columns
from coreops_core.db_roles import apply_chat_grants
from coreops_pipelines.config import PipelineSettings
from coreops_pipelines.roles import apply, role_names


def create_catalog_views(conninfo: str) -> None:
    """One empty-row view per catalog entry, with the catalog's columns and types."""
    with psycopg.connect(conninfo, autocommit=True) as conn:
        for view in VIEWS:
            columns = sql.SQL(", ").join(
                sql.SQL("NULL::{} AS {}").format(sql.SQL(c.type), sql.Identifier(c.name))
                for c in view.columns
            )
            conn.execute(
                sql.SQL("CREATE OR REPLACE VIEW {}.{} AS SELECT {} WHERE false").format(
                    sql.Identifier(CHAT_SCHEMA), sql.Identifier(view.name), columns
                )
            )


@pytest.fixture
def chat_views(db_settings: PipelineSettings) -> Iterator[PipelineSettings]:
    apply(db_settings)
    create_catalog_views(db_settings.dbt_conninfo())
    apply_chat_grants(db_settings.dbt_conninfo(), role_names(db_settings))
    yield db_settings
    with psycopg.connect(db_settings.dbt_conninfo(), autocommit=True) as conn:
        for view in VIEWS:
            conn.execute(
                sql.SQL("DROP VIEW IF EXISTS {}.{}").format(
                    sql.Identifier(CHAT_SCHEMA), sql.Identifier(view.name)
                )
            )


@pytest.mark.parametrize("scope", list(Scope))
def test_each_scope_reads_exactly_its_columns(chat_views: PipelineSettings, scope: Scope) -> None:
    with psycopg.connect(chat_views.chat_conninfo(scope.value), autocommit=True) as conn:
        for view in VIEWS:
            granted = {c.name for c in visible_columns(view, scope)}
            for column in view.columns:
                statement = sql.SQL("SELECT count({}) FROM {}").format(
                    sql.Identifier(column.name), sql.Identifier(view.name)
                )
                if column.name in granted:
                    assert conn.execute(statement).fetchone() == (0,)
                else:
                    with pytest.raises(errors.InsufficientPrivilege):
                        conn.execute(statement)


def test_select_star_is_refused_where_a_column_is_withheld(chat_views: PipelineSettings) -> None:
    with (
        psycopg.connect(chat_views.chat_conninfo("support"), autocommit=True) as conn,
        pytest.raises(errors.InsufficientPrivilege),
    ):
        conn.execute("SELECT * FROM orders")


def test_grants_are_reapplied_after_a_view_is_recreated(chat_views: PipelineSettings) -> None:
    """dbt drops and recreates views; without re-granting, access fails closed."""
    with psycopg.connect(chat_views.dbt_conninfo(), autocommit=True) as conn:
        conn.execute("DROP VIEW chat.products")
    create_catalog_views(chat_views.dbt_conninfo())
    with (
        psycopg.connect(chat_views.chat_conninfo("exec"), autocommit=True) as conn,
        pytest.raises(errors.InsufficientPrivilege),
    ):
        conn.execute("SELECT count(product_id) FROM products")
    apply_chat_grants(chat_views.dbt_conninfo(), role_names(chat_views))
    with psycopg.connect(chat_views.chat_conninfo("exec"), autocommit=True) as conn:
        assert conn.execute("SELECT count(product_id) FROM products").fetchone() == (0,)


def test_grant_statements_skip_views_not_built() -> None:
    names = {Scope.EXEC: "e", Scope.SUPPORT: "s", Scope.ANALYST: "a"}
    text = " ".join(str(s.as_string(None)) for s in grant_statements(names, only={"products"}))
    assert '"products"' in text and '"orders"' not in text
