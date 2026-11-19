"""Document loading and chunking (plan section 4). No database, no model."""

import json
from pathlib import Path

import pytest

from coreops_core.rag import HashEmbedder, chunk_document, load_document, load_documents
from coreops_core.rag.documents import MAX_TOKENS, SEPARATOR, DocumentError, anchor_for
from coreops_core.rag.embed import (
    DIMENSIONS,
    EmbeddingModelError,
    ModelManifest,
    file_hashes,
    snapshot_dir,
    verify_model_files,
)
from coreops_core.rag.manifest import MANIFEST_PATH

DOCS = Path(__file__).resolve().parents[3] / "pipelines" / "docs"
SAMPLE = """---
title: Sample policy
slug: sample
version: "1.0"
synthetic: true
---

> **Synthetic document, written for the CoreOps portfolio project.** Invented.

# Sample policy

Intro paragraph.

## Returns

### Window

Customers have 7 days.

### Who pays

The Marketplace pays.

## Refunds

Refunds take 10 business days.
"""


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "doc.md"
    path.write_text(text)
    return path


def test_the_five_company_documents_load_and_are_all_marked_synthetic() -> None:
    docs = load_documents(DOCS)
    assert [d.slug for d in docs] == [
        "metrics-glossary",
        "refund-policy",
        "seller-onboarding",
        "shipping-sop",
        "support-playbook",
    ]
    for doc in docs:
        assert doc.synthetic
        assert "**Synthetic document, written for the CoreOps portfolio project.**" in doc.body


def test_every_chunk_stays_in_one_section_under_the_token_cap() -> None:
    for doc in load_documents(DOCS):
        chunks = chunk_document(doc)
        assert chunks
        assert len({c.chunk_id for c in chunks}) == len(chunks)
        for chunk in chunks:
            assert chunk.token_count <= MAX_TOKENS
            assert "#" not in chunk.text.splitlines()[0][:1]  # no heading inside a chunk
            assert chunk.section_path.startswith(doc.title)
            assert "Synthetic document" not in chunk.text


def test_chunks_carry_their_heading_path_and_anchor(tmp_path: Path) -> None:
    chunks = chunk_document(load_document(write(tmp_path, SAMPLE)))
    assert [(c.section_path, c.anchor, c.text) for c in chunks] == [
        ("Sample policy", "sample-policy", "Intro paragraph."),
        (SEPARATOR.join(["Sample policy", "Returns", "Window"]), "window",
         "Customers have 7 days."),
        (SEPARATOR.join(["Sample policy", "Returns", "Who pays"]), "who-pays",
         "The Marketplace pays."),
        (SEPARATOR.join(["Sample policy", "Refunds"]), "refunds",
         "Refunds take 10 business days."),
    ]  # fmt: skip
    assert chunks[1].chunk_id == "sample#window/1"
    assert chunks[1].embedding_text.startswith(chunks[1].section_path)


def test_a_long_section_is_split_on_paragraphs(tmp_path: Path) -> None:
    paragraph = " ".join(["word"] * 120)
    body = SAMPLE.replace("Refunds take 10 business days.", "\n\n".join([paragraph] * 8))
    chunks = [
        c for c in chunk_document(load_document(write(tmp_path, body))) if c.anchor == "refunds"
    ]
    assert len(chunks) > 1
    assert all(c.token_count <= MAX_TOKENS for c in chunks)


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("# No front matter\n", "no front matter"),
        ("---\ntitle: x\nslug: x\nversion: 1\n---\nbody", "no synthetic"),
        ("---\ntitle: x\nslug: x\nversion: 1\nsynthetic: false\n---\nbody", "must be marked"),
    ],
)
def test_documents_must_have_front_matter_and_be_synthetic(
    tmp_path: Path, text: str, message: str
) -> None:
    with pytest.raises(DocumentError, match=message):
        load_document(write(tmp_path, text))


def test_anchors_match_github_style() -> None:
    assert (
        anchor_for("Right of withdrawal (change of mind)") == "right-of-withdrawal-change-of-mind"
    )
    assert anchor_for("1. Purchase and payment approval") == "1-purchase-and-payment-approval"


def test_hash_embedder_is_deterministic_and_normalised() -> None:
    embedder = HashEmbedder()
    a, b = embedder.embed_passages(["refund within 7 days", "refund within 7 days"])
    assert a == b and len(a) == DIMENSIONS
    assert abs(sum(v * v for v in a) - 1.0) < 1e-9


def test_model_files_are_checked_against_the_manifest(tmp_path: Path) -> None:
    folder = snapshot_dir(tmp_path, "rev1")
    folder.mkdir(parents=True)
    (folder / "model.onnx").write_bytes(b"weights")
    manifest = ModelManifest("m", "repo", "rev1", file_hashes(folder))
    verify_model_files(tmp_path, manifest)
    (folder / "model.onnx").write_bytes(b"tampered")
    with pytest.raises(EmbeddingModelError, match="doesn't match"):
        verify_model_files(tmp_path, manifest)
    with pytest.raises(EmbeddingModelError, match="make rag-model"):
        verify_model_files(tmp_path / "empty", manifest)


def test_the_manifest_round_trips_and_stores_files_as_a_list(tmp_path: Path) -> None:
    hashes = {"tokenizer.json": "ab" * 32, "a.onnx": "cd" * 32}
    manifest = ModelManifest("m", "repo", "rev1", hashes)
    path = tmp_path / "manifest.json"
    manifest.write(path)
    assert ModelManifest.read(path) == manifest
    # A list of {name, sha256}: no "tokenizer.json": "<hash>" line for secret scanners to flag.
    stored = json.loads(path.read_text())["files"]
    assert stored == [
        {"name": "a.onnx", "sha256": "cd" * 32},
        {"name": "tokenizer.json", "sha256": "ab" * 32},
    ]


def test_the_committed_manifest_reads() -> None:
    manifest = ModelManifest.read(MANIFEST_PATH)
    assert manifest.revision and len(manifest.files) == 5
    assert all(len(h) == 64 for h in manifest.files.values())
