"""Where the committed embedding-model manifest lives (read by the API and `make rag-model`)."""

from pathlib import Path

MANIFEST_PATH = Path(__file__).parent / "embedding_manifest.json"
