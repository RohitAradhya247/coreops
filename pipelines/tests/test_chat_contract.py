"""Contract test: the dbt-built chat views match coreops_core.chat_access (marker `contract`).

Needs COREOPS_CONTRACT_DATABASE_URL (any role on a database where `dbt build` has run and the
roles are applied; CI uses the API role). Reads pg_catalog, which every role may read, so it sees
the views and grants without being granted them. Checks, against the real built database:
1. the chat views and their columns and types are exactly the catalog's;
2. no view runs with the caller's rights (security_invoker), so the chat logins need no marts grant;
3. each real chat login holds SELECT on exactly the catalog's columns for its scope, and nothing on
   marts (docs/plans/phase-4.md, section 1).
"""

import os

import pytest
from sqlalchemy import create_engine, text

from coreops_core.chat_access import CHAT_SCHEMA, VIEWS, Scope, visible_columns
from coreops_core.db_roles import RoleNames

pytestmark = pytest.mark.contract

URL = os.environ.get("COREOPS_CONTRACT_DATABASE_URL")
needs_db = pytest.mark.skipif(not URL, reason="set COREOPS_CONTRACT_DATABASE_URL (CI does)")

TYPE_NAMES = {"timestamp": "timestamp without time zone"}

COLUMNS_SQL = text(
    """
    SELECT c.relname, a.attname, format_type(a.atttypid, NULL)
    FROM pg_class c
    JOIN pg_namespace n ON n.oid = c.relnamespace
    JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped
    WHERE n.nspname = :schema AND c.relkind = 'v'
    """
)


@needs_db
def test_chat_views_match_the_catalog() -> None:
    engine = create_engine(str(URL))
    with engine.connect() as conn:
        rows = conn.execute(COLUMNS_SQL, {"schema": CHAT_SCHEMA}).all()
        options = conn.execute(
            text(
                "SELECT c.relname, coalesce(c.reloptions::text, '') FROM pg_class c "
                "JOIN pg_namespace n ON n.oid = c.relnamespace "
                "WHERE n.nspname = :schema AND c.relkind = 'v'"
            ),
            {"schema": CHAT_SCHEMA},
        ).all()
    built: dict[str, dict[str, str]] = {}
    for view, column, type_ in rows:
        built.setdefault(view, {})[column] = type_
    expected = {v.name: {c.name: TYPE_NAMES.get(c.type, c.type) for c in v.columns} for v in VIEWS}
    assert built == expected
    assert all("security_invoker" not in opts for _, opts in options)


@needs_db
@pytest.mark.parametrize("scope", list(Scope))
def test_real_chat_logins_hold_exactly_their_columns(scope: Scope) -> None:
    role = RoleNames().chat_roles()[scope]
    engine = create_engine(str(URL))
    with engine.connect() as conn:
        for view in VIEWS:
            granted = {c.name for c in visible_columns(view, scope)}
            for column in view.columns:
                # By oid: naming the view would need USAGE on the chat schema.
                held = conn.execute(
                    text(
                        "SELECT has_column_privilege(:role, c.oid, :col, 'SELECT') "
                        "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
                        "WHERE n.nspname = :schema AND c.relname = :view"
                    ),
                    {"role": role, "schema": CHAT_SCHEMA, "view": view.name, "col": column.name},
                ).scalar_one()
                assert held is (column.name in granted), (role, view.name, column.name)
        marts = conn.execute(
            text("SELECT has_schema_privilege(:role, 'marts', 'USAGE')"), {"role": role}
        ).scalar_one()
        assert marts is False
