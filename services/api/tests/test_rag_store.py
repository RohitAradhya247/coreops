"""Indexing and hybrid retrieval in pgvector, with the test embedder (TEST_DATABASE_URL)."""

from pathlib import Path

import psycopg
import pytest

from coreops_core.rag import HashEmbedder, chunk_document, index_documents, load_documents, retrieve

from .conftest import ApiTestDb

DOCS = Path(__file__).resolve().parents[3] / "pipelines" / "docs"


@pytest.fixture(scope="module")
def indexed(api_db: ApiTestDb) -> ApiTestDb:
    docs = load_documents(DOCS)
    chunks = {d.slug: chunk_document(d) for d in docs}
    index_documents(api_db.conninfo("migrator"), docs, chunks, HashEmbedder(), force=True)
    return api_db


def test_reindexing_unchanged_documents_does_nothing(indexed: ApiTestDb) -> None:
    docs = load_documents(DOCS)
    chunks = {d.slug: chunk_document(d) for d in docs}
    result = index_documents(indexed.conninfo("migrator"), docs, chunks, HashEmbedder())
    assert result.indexed == [] and len(result.unchanged) == 5
    with psycopg.connect(indexed.conninfo("owner")) as conn:
        row = conn.execute("SELECT count(*) FROM rag.chunks").fetchone()
    assert row is not None and row[0] == sum(len(c) for c in chunks.values())


def test_retrieval_finds_the_right_section_and_reads_as_the_api_role(indexed: ApiTestDb) -> None:
    with psycopg.connect(indexed.conninfo("app")) as conn:
        found = retrieve(
            conn, "seller commission per item price", HashEmbedder(), min_similarity=0.0
        )
    assert found and found[0].slug == "seller-onboarding"
    assert any(c.anchor == "commission" for c in found)


def test_nothing_is_returned_below_the_similarity_floor(indexed: ApiTestDb) -> None:
    with psycopg.connect(indexed.conninfo("app")) as conn:
        assert retrieve(conn, "zzzz qqqq xxxx", HashEmbedder(), min_similarity=0.5) == []


def test_a_removed_document_is_deleted(indexed: ApiTestDb) -> None:
    docs = load_documents(DOCS)
    keep = [d for d in docs if d.slug != "support-playbook"]
    chunks = {d.slug: chunk_document(d) for d in keep}
    result = index_documents(indexed.conninfo("migrator"), keep, chunks, HashEmbedder())
    assert result.removed == ["support-playbook"]
    all_chunks = {d.slug: chunk_document(d) for d in docs}
    index_documents(indexed.conninfo("migrator"), docs, all_chunks, HashEmbedder())
