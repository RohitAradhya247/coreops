"""Download the embedding model and index the company documents (docs/plans/phase-4.md, sec. 4).

Usage:
    uv run python -m coreops_pipelines.rag_index model     (or: make rag-model)
    uv run python -m coreops_pipelines.rag_index index     (or: make rag-index)

`model` downloads bge-small-en-v1.5 (fastembed's ONNX build) into EMBEDDING_CACHE_DIR once and
checks its revision and file checksums against coreops_core/rag/embedding_manifest.json.
`--write-manifest` records them instead (first time only, then commit the file).

`index` chunks pipelines/docs/*.md, embeds the chunks and writes rag.documents and rag.chunks as
the migrator (owner of the rag schema). Unchanged documents are skipped; `--force` re-embeds all.
"""

import argparse
from pathlib import Path

import structlog

from coreops_core.logging import configure_logging
from coreops_core.rag import FastEmbedder, ModelManifest, chunk_document, index_documents
from coreops_core.rag.documents import load_documents
from coreops_core.rag.embed import (
    HF_REPO,
    MODEL_NAME,
    EmbeddingModelError,
    file_hashes,
    snapshot_dir,
)
from coreops_core.rag.manifest import MANIFEST_PATH
from coreops_pipelines.config import PipelineSettings

log = structlog.get_logger(__name__)

DOCS_DIR = Path(__file__).resolve().parents[2] / "docs"


def download_model(cache_dir: Path, *, write_manifest: bool) -> ModelManifest:
    from fastembed import TextEmbedding

    cache_dir.mkdir(parents=True, exist_ok=True)
    TextEmbedding(model_name=MODEL_NAME, cache_dir=str(cache_dir))
    snapshots = sorted((snapshot_dir(cache_dir, "x").parent).iterdir())
    if len(snapshots) != 1:
        raise EmbeddingModelError(
            f"expected one model snapshot in {cache_dir}, found {len(snapshots)}"
        )
    revision = snapshots[0].name
    found = ModelManifest(MODEL_NAME, HF_REPO, revision, file_hashes(snapshots[0]))
    if write_manifest:
        found.write(MANIFEST_PATH)
        log.info("embedding_manifest_written", revision=revision, files=len(found.files))
        return found
    expected = ModelManifest.read(MANIFEST_PATH)
    if found.revision != expected.revision or found.files != expected.files:
        raise EmbeddingModelError(
            f"downloaded model (revision {revision}) doesn't match the committed manifest "
            f"(revision {expected.revision}); review the change, then --write-manifest"
        )
    log.info("embedding_model_verified", revision=revision, files=len(found.files))
    return found


def index(settings: PipelineSettings, *, force: bool) -> None:
    docs = load_documents(DOCS_DIR)
    chunks = {d.slug: chunk_document(d) for d in docs}
    embedder = FastEmbedder(settings.embedding_cache_dir, ModelManifest.read(MANIFEST_PATH))
    index_documents(settings.migrator_conninfo(), docs, chunks, embedder, force=force)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    sub = parser.add_subparsers(dest="command", required=True)
    model = sub.add_parser("model", help="download and verify the embedding model")
    model.add_argument("--write-manifest", action="store_true")
    idx = sub.add_parser("index", help="chunk, embed and store the documents")
    idx.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    settings = PipelineSettings()  # values come from .env / the environment
    configure_logging(settings.log_level)
    if args.command == "model":
        download_model(settings.embedding_cache_dir, write_manifest=args.write_manifest)
    else:
        index(settings, force=args.force)


if __name__ == "__main__":
    main()
