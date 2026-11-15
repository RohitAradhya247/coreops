"""RAG over the synthetic company documents: chunk, embed, store in pgvector, retrieve."""

from coreops_core.rag.documents import (
    Chunk,
    SourceDocument,
    chunk_document,
    load_document,
    load_documents,
)
from coreops_core.rag.embed import (
    Embedder,
    EmbeddingModelError,
    FastEmbedder,
    HashEmbedder,
    ModelManifest,
)
from coreops_core.rag.store import RetrievedChunk, index_documents, retrieve

__all__ = [
    "Chunk",
    "Embedder",
    "EmbeddingModelError",
    "FastEmbedder",
    "HashEmbedder",
    "ModelManifest",
    "RetrievedChunk",
    "SourceDocument",
    "chunk_document",
    "index_documents",
    "load_document",
    "load_documents",
    "retrieve",
]
