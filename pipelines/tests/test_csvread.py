"""Tests for the shared CSV reader."""

from pathlib import Path

import pytest

from coreops_pipelines.csvread import read_csv


def test_bom_is_stripped_and_multiline_records_get_record_and_line_numbers(
    tmp_path: Path,
) -> None:
    path = tmp_path / "f.csv"
    path.write_bytes('﻿id,comment\n1,plain\n2,"two\nlines"\n3,after\n'.encode())
    header, records = read_csv(path)
    rows = list(records)
    assert header == ["id", "comment"]
    assert [(r.source_row, r.source_line, r.fields) for r in rows] == [
        (1, 2, ["1", "plain"]),
        (2, 3, ["2", "two\nlines"]),
        (3, 5, ["3", "after"]),
    ]


def test_invalid_utf8_fails_loudly(tmp_path: Path) -> None:
    path = tmp_path / "bad.csv"
    path.write_bytes(b"id\n\xff\xfe\n")
    # The text layer decodes in blocks, so the error may come from the header read.
    with pytest.raises(UnicodeDecodeError):
        _, records = read_csv(path)
        list(records)


def test_empty_file_is_an_error(tmp_path: Path) -> None:
    path = tmp_path / "empty.csv"
    path.write_bytes(b"")
    with pytest.raises(ValueError, match="empty"):
        read_csv(path)
