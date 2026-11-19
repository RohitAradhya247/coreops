"""Write chunks to pgvector and retrieve them (docs/plans/phase-4.md, section 4).

Indexing (as the migrator, `make rag-index`) is idempotent: a document whose file hash is
unchanged is skipped; a changed one has its chunks replaced in one transaction; a document no
longer in the folder is deleted.

Retrieval is hybrid: the top VECTOR_K chunks by cosine similarity and the top TEXT_K by
full-text rank are merged by reciprocal rank fusion, and the best FINAL_K are kept, but only
chunks whose cosine similarity reaches MIN_SIMILARITY. If none does, nothing is returned and the
answer is "the documents don't cover that".
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
import psycopg
import structlog
from pgvector.psycopg import register_vector

from coreops_core.rag.documents import Chunk, SourceDocument
from coreops_core.rag.embed import Embedder

log = structlog.get_logger(__name__)

VECTOR_K = 8
TEXT_K = 8
FINAL_K = 5
RRF_K = 60
# Checked on the dev split of the eval set (evals/chatbot) on 2026-11-19, real bge model, and kept:
# the top similarity of every dev docs and both question was 0.695-0.920; the one plainly
# off-topic question (weather) was 0.541, below the floor. Two other out-of-scope questions (a
# competitor's GMV, 0.626; a seller that doesn't exist, 0.719) share the documents' vocabulary, so
# no floor separates them: the router refuses those. A floor near 0.65 would leave a margin of
# only 0.045 to the lowest docs question, from 7 questions. See the Phase 4 report.
MIN_SIMILARITY = 0.55


@dataclass(frozen=True)
class IndexResult:
    indexed: list[str]
    unchanged: list[str]
    removed: list[str]
    chunks: dict[str, int]


@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: str
    slug: str
    title: str
    section_path: str
    anchor: str
    text: str
    similarity: float
    rrf_score: float


def index_documents(
    conninfo: str,
    docs: Sequence[SourceDocument],
    chunks: dict[str, list[Chunk]],
    embedder: Embedder,
    *,
    force: bool = False,
) -> IndexResult:
    indexed, unchanged = [], []
    with psycopg.connect(conninfo) as conn:
        register_vector(conn)
        rows = conn.execute("SELECT slug, content_sha256 FROM rag.documents").fetchall()
        existing: dict[str, str] = {str(slug): str(sha) for slug, sha in rows}
        for doc in docs:
            if not force and existing.get(doc.slug) == doc.sha256:
                unchanged.append(doc.slug)
                continue
            _replace_document(conn, doc, chunks[doc.slug], embedder)
            indexed.append(doc.slug)
        removed = sorted(set(existing) - {d.slug for d in docs})
        if removed:
            conn.execute("DELETE FROM rag.documents WHERE slug = ANY(%s)", (removed,))
    result = IndexResult(indexed, unchanged, removed, {d.slug: len(chunks[d.slug]) for d in docs})
    log.info("rag_indexed", indexed=indexed, unchanged=unchanged, removed=removed,
             chunks=result.chunks)  # fmt: skip
    return result


def _replace_document(
    conn: psycopg.Connection[Any], doc: SourceDocument, chunks: list[Chunk], embedder: Embedder
) -> None:
    vectors = embedder.embed_passages([c.embedding_text for c in chunks])
    with conn.transaction():
        conn.execute("DELETE FROM rag.documents WHERE slug = %s", (doc.slug,))
        row = conn.execute(
            "INSERT INTO rag.documents (slug, title, version, content_sha256, synthetic, body) "
            "VALUES (%s, %s, %s, %s, %s, %s) RETURNING doc_id",
            (doc.slug, doc.title, doc.version, doc.sha256, doc.synthetic, doc.body),
        ).fetchone()
        assert row is not None
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO rag.chunks (chunk_id, doc_id, section_path, anchor, ordinal, text,"
                " token_count, embedding) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                [
                    (c.chunk_id, row[0], c.section_path, c.anchor, c.ordinal, c.text,
                     c.token_count, np.array(v, dtype=np.float32))
                    for c, v in zip(chunks, vectors, strict=True)
                ],
            )  # fmt: skip


SEARCH_SQL = """
WITH vec AS (
    SELECT chunk_id FROM rag.chunks ORDER BY embedding <=> %(q)s LIMIT %(vk)s
), txt AS (
    SELECT c.chunk_id FROM rag.chunks c, websearch_to_tsquery('english', %(text)s) query
    WHERE c.tsv @@ query ORDER BY ts_rank_cd(c.tsv, query) DESC LIMIT %(tk)s
)
SELECT c.chunk_id, d.slug, d.title, c.section_path, c.anchor, c.text,
       1 - (c.embedding <=> %(q)s) AS similarity,
       (SELECT array_position(array_agg(chunk_id), c.chunk_id) FROM vec) AS vec_rank,
       (SELECT array_position(array_agg(chunk_id), c.chunk_id) FROM txt) AS txt_rank
FROM rag.chunks c JOIN rag.documents d USING (doc_id)
WHERE c.chunk_id IN (SELECT chunk_id FROM vec UNION SELECT chunk_id FROM txt)
"""


def retrieve(
    conn: psycopg.Connection[Any],
    query: str,
    embedder: Embedder,
    *,
    min_similarity: float = MIN_SIMILARITY,
    final_k: int = FINAL_K,
) -> list[RetrievedChunk]:
    register_vector(conn)
    vector = np.array(embedder.embed_query(query), dtype=np.float32)
    rows = conn.execute(
        SEARCH_SQL, {"q": vector, "text": query, "vk": VECTOR_K, "tk": TEXT_K}
    ).fetchall()
    scored = []
    for chunk_id, slug, title, path, anchor, text, similarity, vec_rank, txt_rank in rows:
        rrf = sum(1 / (RRF_K + r) for r in (vec_rank, txt_rank) if r is not None)
        scored.append(
            RetrievedChunk(chunk_id, slug, title, path, anchor, text, float(similarity), rrf)
        )
    scored.sort(key=lambda c: c.rrf_score, reverse=True)
    return [c for c in scored if c.similarity >= min_similarity][:final_k]
