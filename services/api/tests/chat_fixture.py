"""The chatbot's side of the API test database: chat views, grants, indexed documents.

The chat views here are synthetic (the catalog's columns over generate_series, owned by the dbt
test role), with the real column grants for the three test chat logins, so the pipeline runs
against real Postgres permissions. Documents are indexed with the test HashEmbedder.
"""

from pathlib import Path
from typing import Any

import psycopg

from coreops_core.chat_access import Scope
from coreops_core.db_roles import apply_chat_grants
from coreops_core.rag import HashEmbedder, chunk_document, index_documents, load_documents
from coreops_core.testing import TEST_ROLE_NAMES, TEST_ROLE_PASSWORDS, catalog_view_statements

from .conftest import ApiTestDb

DOCS = Path(__file__).resolve().parents[3] / "pipelines" / "docs"
CHAT_ROWS = 40
EVAL_KEY = "an-eval-key-for-tests-that-is-long-enough-1234"  # gitleaks:allow (test value)


def prepare(api_db: ApiTestDb) -> None:
    dbt = api_db.server.conninfo(
        dbname=api_db.name, user=TEST_ROLE_NAMES.dbt, password=TEST_ROLE_PASSWORDS.dbt
    )
    with psycopg.connect(dbt, autocommit=True) as conn:
        for statement in catalog_view_statements(rows=CHAT_ROWS):
            conn.execute(statement.encode())
    apply_chat_grants(dbt, TEST_ROLE_NAMES)
    docs = load_documents(DOCS)
    chunks = {d.slug: chunk_document(d) for d in docs}
    index_documents(api_db.conninfo("migrator"), docs, chunks, HashEmbedder(), force=True)


def chat_url(api_db: ApiTestDb, scope: Scope) -> str:
    role = TEST_ROLE_NAMES.chat_roles()[scope]
    password = getattr(TEST_ROLE_PASSWORDS, f"chat_{scope.value}")
    return api_db.server.url(api_db.name, role, password)


def chat_settings(api_db: ApiTestDb, **overrides: Any) -> dict[str, Any]:
    values: dict[str, Any] = {
        "chat_exec_database_url": chat_url(api_db, Scope.EXEC),
        "chat_support_database_url": chat_url(api_db, Scope.SUPPORT),
        "chat_analyst_database_url": chat_url(api_db, Scope.ANALYST),
        "chat_scripted_llm": True,
        "allow_placeholder_secrets": True,
        "chat_eval_key": EVAL_KEY,
    }
    values.update(overrides)
    return values
