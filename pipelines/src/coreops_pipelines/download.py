"""Get the Olist dataset into DATA_DIR and prove it is the expected one.

Usage:
    uv run python -m coreops_pipelines.download [--write-manifest]

Two ways in, same checks after:
- Kaggle API: needs KAGGLE_API_TOKEN (or KAGGLE_USERNAME + KAGGLE_KEY) in .env.
- Manual fallback: put brazilian-ecommerce.zip in $DATA_DIR/olist/download/
  yourself; the script then skips the download.

The zip is treated as untrusted: its member names are checked against the
nine expected files before anything is written, and each member is written by
name into a fresh directory (no `extractall`, so no path traversal).
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import structlog

from coreops_core.logging import configure_logging
from coreops_pipelines.config import PipelineSettings
from coreops_pipelines.manifest import (
    MANIFEST_PATH,
    build_manifest,
    read_manifest,
    sha256_file,
    verify,
    write_manifest,
)
from coreops_pipelines.olist import EXPECTED_FILES, KAGGLE_DATASET, ZIP_NAME

log = structlog.get_logger(__name__)


class DownloadError(RuntimeError):
    """The data could not be obtained or did not pass the checks."""


def kaggle_env(settings: PipelineSettings) -> dict[str, str]:
    """Environment for the Kaggle CLI subprocess. Credentials go here and nowhere else."""
    env = dict(os.environ)
    if settings.kaggle_api_token is not None:
        env["KAGGLE_API_TOKEN"] = settings.kaggle_api_token.get_secret_value()
    elif settings.kaggle_username and settings.kaggle_key is not None:
        env["KAGGLE_USERNAME"] = settings.kaggle_username
        env["KAGGLE_KEY"] = settings.kaggle_key.get_secret_value()
    else:
        raise DownloadError(
            "No Kaggle credentials. Either set KAGGLE_API_TOKEN in .env, or download "
            f"{ZIP_NAME} from https://www.kaggle.com/datasets/{KAGGLE_DATASET} and put it in "
            f"{settings.olist_dir / 'download'}"
        )
    return env


def download_with_kaggle(settings: PipelineSettings, download_dir: Path) -> None:
    kaggle = Path(sys.executable).with_name("kaggle")
    command = [str(kaggle), "datasets", "download", "-d", KAGGLE_DATASET, "-p", str(download_dir)]
    log.info("kaggle_download_start", dataset=KAGGLE_DATASET, target=str(download_dir))
    result = subprocess.run(  # fixed argv, no shell
        command, env=kaggle_env(settings), capture_output=True, text=True, check=False
    )
    if result.returncode != 0:
        # The CLI never echoes the token; stderr is safe to show.
        raise DownloadError(f"kaggle CLI failed ({result.returncode}): {result.stderr.strip()}")


def check_zip_members(zip_path: Path) -> list[zipfile.ZipInfo]:
    """Return the zip's members if they are exactly the expected flat CSV files."""
    with zipfile.ZipFile(zip_path) as archive:
        members = archive.infolist()
    names = {m.filename for m in members}
    if names != EXPECTED_FILES:
        raise DownloadError(
            f"{zip_path.name}: unexpected contents. "
            f"Missing: {sorted(EXPECTED_FILES - names)}; extra: {sorted(names - EXPECTED_FILES)}"
        )
    return members


def extract(zip_path: Path, target_dir: Path) -> None:
    """Write each expected member into a fresh directory, then swap it into place."""
    members = check_zip_members(zip_path)
    staging_dir = target_dir.with_name(target_dir.name + ".tmp")
    shutil.rmtree(staging_dir, ignore_errors=True)
    staging_dir.mkdir(parents=True)
    with zipfile.ZipFile(zip_path) as archive:
        for member in members:
            # Names were checked against EXPECTED_FILES, which are plain file names.
            with archive.open(member) as src, (staging_dir / member.filename).open("wb") as dst:
                shutil.copyfileobj(src, dst)
    shutil.rmtree(target_dir, ignore_errors=True)
    staging_dir.rename(target_dir)


def record_download(info_path: Path, zip_path: Path, method: str) -> None:
    """Write download.json. A rerun on the same zip keeps how it was first obtained."""
    zip_sha256 = sha256_file(zip_path)
    if info_path.exists():
        previous = json.loads(info_path.read_text())
        if previous.get("zip_sha256") == zip_sha256:
            method = previous.get("method", method)
    info = {
        "dataset": KAGGLE_DATASET,
        "method": method,
        "zip_sha256": zip_sha256,
        "zip_size_bytes": zip_path.stat().st_size,
        "checked_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    info_path.write_text(json.dumps(info, indent=2) + "\n")


def run(settings: PipelineSettings, write_new_manifest: bool) -> None:
    download_dir = settings.olist_dir / "download"
    extracted_dir = settings.olist_dir / "extracted"
    download_dir.mkdir(parents=True, exist_ok=True)
    zip_path = download_dir / ZIP_NAME

    if zip_path.exists():
        method = "existing file (manual or earlier download)"
        log.info("zip_present_skipping_download", path=str(zip_path))
    else:
        method = "kaggle api"
        download_with_kaggle(settings, download_dir)
        if not zip_path.exists():
            raise DownloadError(f"kaggle CLI finished but {zip_path} is missing")

    extract(zip_path, extracted_dir)
    record_download(download_dir / "download.json", zip_path, method)

    if write_new_manifest:
        write_manifest(build_manifest(extracted_dir))
        log.info("manifest_written", path=str(MANIFEST_PATH))
        return
    if not MANIFEST_PATH.exists():
        raise DownloadError(
            f"No manifest at {MANIFEST_PATH}. Run with --write-manifest once, review it, commit it."
        )
    problems = verify(extracted_dir, read_manifest())
    if problems:
        raise DownloadError("files do not match the manifest:\n  " + "\n  ".join(problems))
    log.info("olist_files_verified", directory=str(extracted_dir), files=len(EXPECTED_FILES))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--write-manifest",
        action="store_true",
        help="record the current files as the expected ones (first run only; review the diff)",
    )
    args = parser.parse_args()
    settings = PipelineSettings()  # values come from .env / the environment
    configure_logging(settings.log_level)
    try:
        run(settings, write_new_manifest=args.write_manifest)
    except DownloadError as exc:
        log.error("download_failed", error=str(exc))
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
