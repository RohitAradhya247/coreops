"""Load the Olist CSVs into the `raw` schema. Rerunning gives the same result.

Usage:
    uv run python -m coreops_pipelines.load [--force] [--source DIR]

- Default source is $DATA_DIR/olist/extracted, checked against the committed
  manifest first. `--source DIR` loads another folder (the CI fixtures) and
  skips the manifest check.
- Each table loads in one transaction: truncate, COPY, record the result in
  raw._load_log. If anything fails the transaction rolls back and the
  previous data stays.
- A table whose file hash matches its last successful load is skipped,
  unless --force.
- A row that has the wrong number of fields or a value that won't parse as
  its column type goes to raw._load_rejects with the reason. Nothing is
  dropped silently: rows_read = rows_loaded + rows_rejected, always.

Runs as coreops_dbt (run `make db-roles` first).
"""

import argparse
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

import psycopg
import structlog
from psycopg import sql

from coreops_core.logging import configure_logging
from coreops_pipelines.config import PipelineSettings
from coreops_pipelines.csvread import Record, read_csv
from coreops_pipelines.manifest import read_manifest, sha256_file, verify
from coreops_pipelines.olist import TABLES, ColType, TableSpec

log = structlog.get_logger(__name__)

TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M:%S"
INT_PATTERN = re.compile(r"-?\d+")
META_DDL = """
CREATE TABLE IF NOT EXISTS raw._load_log (
    load_id        uuid        NOT NULL,
    table_name     text        NOT NULL,
    file_name      text        NOT NULL,
    file_sha256    text        NOT NULL,
    status         text        NOT NULL CHECK (status IN ('success', 'failed')),
    rows_read      integer,
    rows_loaded    integer,
    rows_rejected  integer,
    error          text,
    started_at     timestamptz NOT NULL,
    finished_at    timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (load_id, table_name)
);
CREATE TABLE IF NOT EXISTS raw._load_rejects (
    load_id      uuid    NOT NULL,
    table_name   text    NOT NULL,
    source_row   integer NOT NULL,
    source_line  integer NOT NULL,
    reason       text    NOT NULL,
    raw_fields   text[]  NOT NULL,
    PRIMARY KEY (table_name, source_row)
);
-- now() is the transaction start, which made every load look instant. Fix older databases.
ALTER TABLE raw._load_log ALTER COLUMN finished_at SET DEFAULT clock_timestamp();
"""


class LoadError(RuntimeError):
    """A whole file could not be loaded (as opposed to a single rejected row)."""


class RejectedValueError(ValueError):
    """One value in a row did not parse as its column type."""


@dataclass(frozen=True)
class LoadResult:
    table: str
    status: str  # "loaded" or "skipped"
    rows_read: int = 0
    rows_loaded: int = 0
    rows_rejected: int = 0


def parse_value(text: str, col_type: ColType) -> object:
    """Turn one CSV field into a Python value for its raw column. Empty string means NULL."""
    if text == "":
        return None
    match col_type:
        case ColType.TEXT:
            return text  # raw keeps text exactly as delivered; staging trims
        case ColType.INT:
            if not INT_PATTERN.fullmatch(text):
                raise RejectedValueError(f"not an integer: {text!r}")
            return int(text)
        case ColType.NUMERIC:
            try:
                value = Decimal(text)
            except InvalidOperation:
                raise RejectedValueError(f"not a number: {text!r}") from None
            exponent = value.as_tuple().exponent
            if not value.is_finite() or (isinstance(exponent, int) and exponent < -2):
                # numeric(12,2) would round this silently; refuse instead.
                raise RejectedValueError(f"not a 2-decimal amount: {text!r}")
            return value
        case ColType.FLOAT:
            try:
                number = float(text)
            except ValueError:
                raise RejectedValueError(f"not a number: {text!r}") from None
            if number != number or number in (float("inf"), float("-inf")):
                raise RejectedValueError(f"not a finite number: {text!r}")
            return number
        case ColType.TIMESTAMP:
            try:
                return datetime.strptime(text, TIMESTAMP_FORMAT)
            except ValueError:
                raise RejectedValueError(f"not a YYYY-MM-DD HH:MM:SS timestamp: {text!r}") from None


def parse_record(spec: TableSpec, record: Record) -> list[object]:
    """Parse every field of a record, or raise RejectedValueError saying why not."""
    if len(record.fields) != len(spec.columns):
        raise RejectedValueError(f"expected {len(spec.columns)} fields, got {len(record.fields)}")
    values: list[object] = []
    for (name, col_type), text in zip(spec.columns, record.fields, strict=True):
        try:
            values.append(parse_value(text, col_type))
        except RejectedValueError as exc:
            raise RejectedValueError(f"{name}: {exc}") from None
    return values


def table_ddl(spec: TableSpec) -> sql.Composed:
    """CREATE TABLE for one raw table, generated from its spec (one source of truth)."""
    columns: list[sql.Composable] = [
        sql.SQL("{} {}").format(sql.Identifier(name), sql.SQL(col_type.value))
        for name, col_type in spec.columns
    ]
    columns += [
        sql.SQL("_load_id uuid NOT NULL"),
        sql.SQL("_source_row integer NOT NULL"),
        sql.SQL("_source_line integer NOT NULL"),
        sql.SQL("_loaded_at timestamptz NOT NULL DEFAULT now()"),
    ]
    return sql.SQL("CREATE TABLE IF NOT EXISTS raw.{} ({})").format(
        sql.Identifier(spec.table), sql.SQL(", ").join(columns)
    )


def last_loaded_hash(conn: psycopg.Connection[tuple[object, ...]], table: str) -> str | None:
    row = conn.execute(
        "SELECT file_sha256 FROM raw._load_log WHERE table_name = %s AND status = 'success' "
        "ORDER BY finished_at DESC LIMIT 1",
        (table,),
    ).fetchone()
    return str(row[0]) if row else None


def copy_rows(
    conn: psycopg.Connection[tuple[object, ...]], spec: TableSpec, path: Path, load_id: uuid.UUID
) -> tuple[int, int, int]:
    """Stream the file into the (already truncated) table. Returns (read, loaded, rejected)."""
    header, records = read_csv(path)
    if header != spec.header:
        raise LoadError(f"{path.name}: header {header} does not match expected {spec.header}")
    target = sql.SQL("COPY raw.{} ({}) FROM STDIN").format(
        sql.Identifier(spec.table),
        sql.SQL(", ").join(
            sql.Identifier(c) for c in [*spec.header, "_load_id", "_source_row", "_source_line"]
        ),
    )
    read = loaded = 0
    rejects: list[tuple[object, ...]] = []
    with conn.cursor().copy(target) as copy:
        for record in records:
            read += 1
            try:
                values = parse_record(spec, record)
            except RejectedValueError as exc:
                rejects.append(
                    (load_id, spec.table, record.source_row, record.source_line, str(exc),
                     record.fields)
                )  # fmt: skip
                continue
            copy.write_row([*values, load_id, record.source_row, record.source_line])
            loaded += 1
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO raw._load_rejects "
            "(load_id, table_name, source_row, source_line, reason, raw_fields) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            rejects,
        )
    if read != loaded + len(rejects):  # can't happen; checked because the report relies on it
        raise LoadError(f"{spec.table}: {read} read != {loaded} loaded + {len(rejects)} rejected")
    return read, loaded, len(rejects)


def load_table(
    conn: psycopg.Connection[tuple[object, ...]],
    spec: TableSpec,
    path: Path,
    load_id: uuid.UUID,
    force: bool,
) -> LoadResult:
    file_hash = sha256_file(path)
    if not force and last_loaded_hash(conn, spec.table) == file_hash:
        log.info("table_unchanged_skipped", table=spec.table)
        return LoadResult(spec.table, "skipped")

    started_at = datetime.now(UTC)
    try:
        with conn.transaction():
            conn.execute(sql.SQL("TRUNCATE raw.{}").format(sql.Identifier(spec.table)))
            conn.execute("DELETE FROM raw._load_rejects WHERE table_name = %s", (spec.table,))
            read, loaded, rejected = copy_rows(conn, spec, path, load_id)
            conn.execute(
                "INSERT INTO raw._load_log (load_id, table_name, file_name, file_sha256, status, "
                "rows_read, rows_loaded, rows_rejected, started_at, finished_at) "
                "VALUES (%s, %s, %s, %s, 'success', %s, %s, %s, %s, %s)",
                (load_id, spec.table, path.name, file_hash, read, loaded, rejected,
                 started_at, datetime.now(UTC)),
            )  # fmt: skip
    except Exception as exc:
        # The data transaction rolled back; record the failure on its own.
        conn.execute(
            "INSERT INTO raw._load_log (load_id, table_name, file_name, file_sha256, status, "
            "error, started_at, finished_at) VALUES (%s, %s, %s, %s, 'failed', %s, %s, %s)",
            (load_id, spec.table, path.name, file_hash, str(exc)[:2000],
             started_at, datetime.now(UTC)),
        )  # fmt: skip
        raise
    log.info("table_loaded", table=spec.table, rows_read=read, loaded=loaded, rejected=rejected)
    return LoadResult(spec.table, "loaded", read, loaded, rejected)


def run(
    settings: PipelineSettings, source: Path | None = None, force: bool = False
) -> list[LoadResult]:
    """Load every Olist table from `source` (default: the verified extracted download)."""
    if source is None:
        source = settings.olist_dir / "extracted"
        problems = verify(source, read_manifest())
        if problems:
            raise LoadError("files do not match the manifest:\n  " + "\n  ".join(problems))
    load_id = uuid.uuid4()
    log.info("load_start", load_id=str(load_id), source=str(source))
    with psycopg.connect(settings.dbt_conninfo(), autocommit=True) as conn:
        conn.execute(META_DDL)
        for spec in TABLES:
            conn.execute(table_ddl(spec))
        return [load_table(conn, spec, source / spec.file_name, load_id, force) for spec in TABLES]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--force", action="store_true", help="reload even unchanged files")
    parser.add_argument(
        "--source", type=Path, help="load CSVs from this folder (no manifest check)"
    )
    args = parser.parse_args()
    settings = PipelineSettings()  # values come from .env / the environment
    configure_logging(settings.log_level)
    try:
        run(settings, source=args.source, force=args.force)
    except LoadError as exc:
        log.error("load_failed", error=str(exc))
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
