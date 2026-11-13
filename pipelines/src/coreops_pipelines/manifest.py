"""Checksums and shapes of the Olist files, so a changed or wrong download is caught at once.

The committed `olist_manifest.json` records, per file: byte size, SHA-256,
header and number of data records. It is generated once from a real download
(`make data-download ARGS=--write-manifest`), reviewed, and committed.
"""

import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path

from coreops_pipelines.csvread import read_csv
from coreops_pipelines.olist import EXPECTED_FILES

MANIFEST_PATH = Path(__file__).with_name("olist_manifest.json")


@dataclass(frozen=True)
class FileFacts:
    name: str
    size_bytes: int
    sha256: str
    header: list[str]
    data_rows: int


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def describe_file(path: Path) -> FileFacts:
    header, records = read_csv(path)
    data_rows = sum(1 for _ in records)
    return FileFacts(
        name=path.name,
        size_bytes=path.stat().st_size,
        sha256=sha256_file(path),
        header=header,
        data_rows=data_rows,
    )


def build_manifest(directory: Path) -> dict[str, FileFacts]:
    return {name: describe_file(directory / name) for name in sorted(EXPECTED_FILES)}


def write_manifest(facts: dict[str, FileFacts], path: Path = MANIFEST_PATH) -> None:
    payload = {name: asdict(f) for name, f in sorted(facts.items())}
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def read_manifest(path: Path = MANIFEST_PATH) -> dict[str, FileFacts]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return {name: FileFacts(**values) for name, values in raw.items()}


def verify(directory: Path, expected: dict[str, FileFacts]) -> list[str]:
    """Compare the files in `directory` with the manifest. Returns a list of problems (empty = ok).

    Size and SHA-256 are checked first; the slower header/row-count check
    only runs when the hash differs, to explain what changed.
    """
    problems: list[str] = []
    for name, want in sorted(expected.items()):
        path = directory / name
        if not path.is_file():
            problems.append(f"{name}: missing")
            continue
        if path.stat().st_size == want.size_bytes and sha256_file(path) == want.sha256:
            continue
        got = describe_file(path)
        problems.append(
            f"{name}: content differs from manifest "
            f"(size {got.size_bytes} vs {want.size_bytes}, rows {got.data_rows} vs "
            f"{want.data_rows}, header {'same' if got.header == want.header else 'changed'})"
        )
    extra = {p.name for p in directory.glob("*.csv")} - set(expected)
    problems.extend(f"{name}: not in manifest" for name in sorted(extra))
    return problems
