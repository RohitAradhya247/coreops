"""Tests for the download checks: manifest, zip contents, credentials. No network."""

import json
import zipfile
from collections.abc import Callable
from pathlib import Path

import pytest

from coreops_pipelines.config import PipelineSettings
from coreops_pipelines.download import (
    DownloadError,
    check_zip_members,
    extract,
    kaggle_env,
    record_download,
)
from coreops_pipelines.manifest import build_manifest, read_manifest, verify, write_manifest
from coreops_pipelines.olist import EXPECTED_FILES


def write_csvs(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for name in EXPECTED_FILES:
        (directory / name).write_text("a,b\n1,2\n3,4\n", encoding="utf-8")


def make_zip(path: Path, members: dict[str, str]) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        for name, content in members.items():
            archive.writestr(name, content)
    return path


MakeSettings = Callable[..., PipelineSettings]


def test_manifest_round_trip_and_verify_passes(tmp_path: Path) -> None:
    write_csvs(tmp_path / "csv")
    manifest_path = tmp_path / "manifest.json"
    write_manifest(build_manifest(tmp_path / "csv"), manifest_path)
    facts = read_manifest(manifest_path)
    assert {f.data_rows for f in facts.values()} == {2}
    assert verify(tmp_path / "csv", facts) == []


def test_verify_reports_changed_missing_and_extra_files(tmp_path: Path) -> None:
    csv_dir = tmp_path / "csv"
    write_csvs(csv_dir)
    facts = build_manifest(csv_dir)
    (csv_dir / "olist_orders_dataset.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    (csv_dir / "olist_sellers_dataset.csv").unlink()
    (csv_dir / "surprise.csv").write_text("x\n", encoding="utf-8")
    problems = verify(csv_dir, facts)
    assert any(
        "olist_orders_dataset.csv: content differs" in p and "rows 1 vs 2" in p for p in problems
    )
    assert "olist_sellers_dataset.csv: missing" in problems
    assert "surprise.csv: not in manifest" in problems


def test_zip_with_expected_members_extracts(tmp_path: Path) -> None:
    zip_path = make_zip(tmp_path / "ok.zip", {name: "a\n1\n" for name in EXPECTED_FILES})
    extract(zip_path, tmp_path / "out")
    assert {p.name for p in (tmp_path / "out").iterdir()} == EXPECTED_FILES


@pytest.mark.parametrize("bad_member", ["../evil.csv", "nested/olist_orders_dataset.csv", "x.py"])
def test_zip_with_unexpected_members_is_refused(tmp_path: Path, bad_member: str) -> None:
    members = {name: "a\n" for name in EXPECTED_FILES}
    members[bad_member] = "boom"
    zip_path = make_zip(tmp_path / "bad.zip", members)
    with pytest.raises(DownloadError, match="unexpected contents"):
        check_zip_members(zip_path)
    assert not (tmp_path / "evil.csv").exists()


def test_missing_credentials_explain_the_manual_fallback(settings: PipelineSettings) -> None:
    with pytest.raises(DownloadError, match=r"brazilian-ecommerce\.zip"):
        kaggle_env(settings)


def test_token_is_passed_only_through_the_subprocess_env(make_settings: MakeSettings) -> None:
    env = kaggle_env(make_settings(kaggle_api_token="tok"))
    assert env["KAGGLE_API_TOKEN"] == "tok"


def test_legacy_username_and_key_are_accepted(make_settings: MakeSettings) -> None:
    env = kaggle_env(make_settings(kaggle_username="me", kaggle_key="k"))
    assert (env["KAGGLE_USERNAME"], env["KAGGLE_KEY"]) == ("me", "k")


def test_rerun_on_same_zip_keeps_the_original_method(tmp_path: Path) -> None:
    zip_path = make_zip(tmp_path / "data.zip", {"a.csv": "a\n1\n"})
    info_path = tmp_path / "download.json"
    record_download(info_path, zip_path, "kaggle api")
    record_download(info_path, zip_path, "existing file (manual or earlier download)")
    assert json.loads(info_path.read_text())["method"] == "kaggle api"


def test_new_zip_records_its_own_method(tmp_path: Path) -> None:
    info_path = tmp_path / "download.json"
    record_download(info_path, make_zip(tmp_path / "one.zip", {"a.csv": "1"}), "kaggle api")
    record_download(info_path, make_zip(tmp_path / "two.zip", {"b.csv": "2"}), "manual")
    assert json.loads(info_path.read_text())["method"] == "manual"
