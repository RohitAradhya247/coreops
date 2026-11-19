"""Text embeddings for RAG (settles the Phase 4 open decision, plan section 4).

FastEmbedder runs BAAI/bge-small-en-v1.5 through fastembed and ONNX Runtime on the CPU, with no
PyTorch. fastembed's build of the model is Qdrant/bge-small-en-v1.5-onnx-Q (a quantized ONNX
export, 67 MB, 384 dimensions). `make rag-model` downloads it once into EMBEDDING_CACHE_DIR and
records the revision and file checksums; at runtime it is loaded from that folder only
(`local_files_only`), and its files are checked against the manifest, so nothing is downloaded
while serving.

Queries get bge's retrieval instruction; passages are embedded as they are.

HashEmbedder is for tests only: deterministic, no model, no meaning beyond shared words.
"""

import hashlib
import json
import math
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

MODEL_NAME = "BAAI/bge-small-en-v1.5"
HF_REPO = "Qdrant/bge-small-en-v1.5-onnx-Q"
DIMENSIONS = 384
QUERY_INSTRUCTION = "Represent this sentence for searching relevant passages: "


class Embedder(Protocol):
    name: str

    def embed_passages(self, texts: Sequence[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


class EmbeddingModelError(RuntimeError):
    """The model files are missing or don't match the committed manifest."""


@dataclass(frozen=True)
class ModelManifest:
    model: str
    hf_repo: str
    revision: str
    files: dict[str, str]  # path relative to the snapshot folder -> sha256

    # On disk, files is a list of {"name", "sha256"} objects rather than a name -> hash map: a
    # line like "tokenizer.json": "<64 hex>" looks like an API token to secret scanners.
    @classmethod
    def read(cls, path: Path) -> "ModelManifest":
        data = json.loads(path.read_text())
        files = {f["name"]: f["sha256"] for f in data["files"]}
        return cls(data["model"], data["hf_repo"], data["revision"], files)

    def write(self, path: Path) -> None:
        body = {
            "model": self.model,
            "hf_repo": self.hf_repo,
            "revision": self.revision,
            "files": [{"name": n, "sha256": h} for n, h in sorted(self.files.items())],
        }
        path.write_text(json.dumps(body, indent=2) + "\n")


def snapshot_dir(cache_dir: Path, revision: str) -> Path:
    return cache_dir / f"models--{HF_REPO.replace('/', '--')}" / "snapshots" / revision


def file_hashes(folder: Path) -> dict[str, str]:
    return {
        str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(folder.rglob("*"))
        if p.is_file()
    }


def verify_model_files(cache_dir: Path, manifest: ModelManifest) -> None:
    folder = snapshot_dir(cache_dir, manifest.revision)
    if not folder.is_dir():
        raise EmbeddingModelError(
            f"embedding model not found in {cache_dir}; run `make rag-model` first"
        )
    found = file_hashes(folder)
    for name, digest in manifest.files.items():
        if found.get(name) != digest:
            raise EmbeddingModelError(f"embedding model file {name} doesn't match the manifest")


class FastEmbedder:
    name = MODEL_NAME

    def __init__(self, cache_dir: Path, manifest: ModelManifest) -> None:
        from fastembed import TextEmbedding  # imported here: loading ONNX Runtime is slow

        verify_model_files(cache_dir, manifest)
        self._model = TextEmbedding(
            model_name=MODEL_NAME, cache_dir=str(cache_dir), local_files_only=True
        )

    def embed_passages(self, texts: Sequence[str]) -> list[list[float]]:
        return [vector.tolist() for vector in self._model.embed(list(texts))]

    def embed_query(self, text: str) -> list[float]:
        [vector] = list(self._model.embed([QUERY_INSTRUCTION + text]))
        result: list[float] = vector.tolist()
        return result


class HashEmbedder:
    """Tests only: each word adds to one hashed dimension; vectors are normalised."""

    name = "hash-test-embedder"

    def _vector(self, text: str) -> list[float]:
        vector = [0.0] * DIMENSIONS
        for word in re.findall(r"\w+", text.lower()):
            index = int(hashlib.md5(word.encode(), usedforsecurity=False).hexdigest(), 16)
            vector[index % DIMENSIONS] += 1.0
        norm = math.sqrt(sum(v * v for v in vector)) or 1.0
        return [v / norm for v in vector]

    def embed_passages(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._vector(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vector(text)
