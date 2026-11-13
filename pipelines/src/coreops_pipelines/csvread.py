"""Reading Olist CSVs the same way everywhere: UTF-8 (BOM stripped), strict, csv-module quoting."""

import csv
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Record:
    """One CSV record (which may span several file lines, e.g. a multi-line review comment)."""

    source_row: int  # 1-based record number, header excluded
    source_line: int  # 1-based file line where the record starts
    fields: list[str]


def read_csv(path: Path) -> tuple[list[str], Iterator[Record]]:
    """Return the header and an iterator over data records.

    Decoding is strict: invalid UTF-8 raises UnicodeDecodeError and stops the
    load rather than being silently replaced. `utf-8-sig` strips a BOM if the
    file has one.
    """
    handle = path.open(encoding="utf-8-sig", errors="strict", newline="")
    reader = csv.reader(handle)
    try:
        header = next(reader)
    except StopIteration:
        handle.close()
        raise ValueError(f"{path.name}: file is empty") from None

    def records() -> Iterator[Record]:
        with handle:
            row = 0
            while True:
                start_line = reader.line_num + 1  # line_num = lines consumed so far
                try:
                    fields = next(reader)
                except StopIteration:
                    return
                row += 1
                yield Record(source_row=row, source_line=start_line, fields=fields)

    return header, records()
