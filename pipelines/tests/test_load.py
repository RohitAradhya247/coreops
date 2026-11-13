"""Tests for the raw loader: value parsing (no DB) and full loads of the synthetic fixtures (DB)."""

import shutil
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import psycopg
import pytest

from coreops_pipelines import load, roles
from coreops_pipelines.config import PipelineSettings
from coreops_pipelines.csvread import Record
from coreops_pipelines.olist import TABLES, ColType, spec_for_table

FIXTURES = Path(__file__).parent / "fixtures" / "olist"


# --- parsing, no database -------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "col_type", "expected"),
    [
        ("", ColType.INT, None),
        ("", ColType.TEXT, None),
        ("  padded ", ColType.TEXT, "  padded "),
        ("01310", ColType.TEXT, "01310"),
        ("-7", ColType.INT, -7),
        ("49.90", ColType.NUMERIC, Decimal("49.90")),
        ("5", ColType.NUMERIC, Decimal("5")),
        ("-23.5614", ColType.FLOAT, -23.5614),
        ("2017-01-10 09:30:00", ColType.TIMESTAMP, datetime(2017, 1, 10, 9, 30)),
    ],
)
def test_parse_value_accepts(text: str, col_type: ColType, expected: object) -> None:
    assert load.parse_value(text, col_type) == expected


@pytest.mark.parametrize(
    ("text", "col_type"),
    [
        ("1.0", ColType.INT),
        ("abc", ColType.NUMERIC),
        ("1.234", ColType.NUMERIC),  # would be rounded by numeric(12,2)
        ("NaN", ColType.NUMERIC),
        ("nan", ColType.FLOAT),
        ("inf", ColType.FLOAT),
        ("2017-01-10", ColType.TIMESTAMP),
        ("10/01/2017 09:30", ColType.TIMESTAMP),
    ],
)
def test_parse_value_rejects(text: str, col_type: ColType) -> None:
    with pytest.raises(load.RejectedValueError):
        load.parse_value(text, col_type)


def test_parse_record_names_the_bad_column_and_checks_field_count() -> None:
    spec = spec_for_table("olist_sellers")
    with pytest.raises(load.RejectedValueError, match="expected 4 fields, got 3"):
        load.parse_record(spec, Record(1, 2, ["a", "b", "c"]))
    items = spec_for_table("olist_order_items")
    bad = Record(1, 2, ["o", "1", "p", "s", "2018-01-01 00:00:00", "abc", "1.00"])
    with pytest.raises(load.RejectedValueError, match=r"^price: not a number"):
        load.parse_record(items, bad)


# --- full loads against a real database ------------------------------------------------


@pytest.fixture
def loaded(db_settings: PipelineSettings) -> PipelineSettings:
    roles.apply(db_settings)
    load.run(db_settings, source=FIXTURES, force=True)
    return db_settings


def query(settings: PipelineSettings, statement: str) -> list[tuple[object, ...]]:
    with psycopg.connect(settings.dbt_conninfo()) as conn:
        return conn.execute(statement).fetchall()


def test_every_row_is_loaded_or_rejected(loaded: PipelineSettings) -> None:
    rows = query(
        loaded,
        "SELECT DISTINCT ON (table_name) table_name, rows_read, rows_loaded, rows_rejected "
        "FROM raw._load_log WHERE status = 'success' ORDER BY table_name, finished_at DESC",
    )
    counts = {str(t): (int(str(r)), int(str(ok)), int(str(bad))) for t, r, ok, bad in rows}
    assert set(counts) == {spec.table for spec in TABLES}
    assert all(r == ok + bad for r, ok, bad in counts.values())
    assert counts["olist_orders"] == (24, 24, 0)
    assert counts["olist_order_items"] == (26, 25, 1)
    assert counts["olist_sellers"] == (5, 4, 1)
    assert counts["olist_order_reviews"] == (17, 17, 0)
    for spec in TABLES:
        (in_table,) = query(loaded, f"SELECT count(*) FROM raw.{spec.table}")[0]
        assert in_table == counts[spec.table][1]


def test_load_log_records_a_real_duration(loaded: PipelineSettings) -> None:
    # Regression: finished_at used to default to now() (transaction start).
    rows = query(
        loaded,
        "SELECT finished_at - started_at FROM raw._load_log WHERE load_id = "
        "(SELECT load_id FROM raw._load_log ORDER BY started_at DESC LIMIT 1)",
    )
    assert rows
    assert all(duration.total_seconds() > 0 for (duration,) in rows)  # type: ignore[attr-defined]


def test_rejects_keep_reason_position_and_original_fields(loaded: PipelineSettings) -> None:
    rejects = query(
        loaded,
        "SELECT table_name, source_row, source_line, reason, raw_fields[6] "
        "FROM raw._load_rejects ORDER BY table_name",
    )
    assert rejects == [
        ("olist_order_items", 26, 27, "price: not a number: 'abc'", "abc"),
        ("olist_sellers", 5, 6, "expected 4 fields, got 3", None),
    ]


def test_multiline_review_keeps_text_and_records_row_vs_line(loaded: PipelineSettings) -> None:
    rows = query(
        loaded,
        "SELECT _source_row, _source_line, review_comment_message FROM raw.olist_order_reviews "
        "WHERE _source_row IN (3, 4) ORDER BY _source_row",
    )
    assert rows == [
        (3, 4, 'Produto chegou "atrasado".\nNão recomendo.'),
        (4, 6, "Tudo certo"),  # starts on line 6 because record 3 spans two lines
    ]


def test_bom_zip_zeros_and_nulls_survive(loaded: PipelineSettings) -> None:
    assert query(loaded, "SELECT count(*) FROM raw.product_category_name_translation")[0] == (4,)
    zips = query(loaded, "SELECT customer_zip_code_prefix FROM raw.olist_customers")
    assert ("01310",) in zips
    (null_approvals,) = query(
        loaded, "SELECT count(*) FROM raw.olist_orders WHERE order_approved_at IS NULL"
    )[0]
    assert null_approvals == 4


def test_rerun_skips_unchanged_files_and_force_gives_identical_tables(
    loaded: PipelineSettings,
) -> None:
    before = query(loaded, "SELECT count(*), sum(price) FROM raw.olist_order_items")
    results = load.run(loaded, source=FIXTURES)
    assert {r.status for r in results} == {"skipped"}
    load.run(loaded, source=FIXTURES, force=True)
    assert query(loaded, "SELECT count(*), sum(price) FROM raw.olist_order_items") == before
    assert query(loaded, "SELECT count(*) FROM raw._load_rejects") == [(2,)]


def test_bad_header_fails_and_keeps_previous_data(loaded: PipelineSettings, tmp_path: Path) -> None:
    source = tmp_path / "olist"
    shutil.copytree(FIXTURES, source)
    orders = source / "olist_orders_dataset.csv"
    lines = orders.read_text(encoding="utf-8").splitlines(keepends=True)
    orders.write_text(lines[0].replace("order_status", "status") + lines[1], encoding="utf-8")
    with pytest.raises(load.LoadError, match="header"):
        load.run(loaded, source=source, force=True)
    assert query(loaded, "SELECT count(*) FROM raw.olist_orders") == [(24,)]
    (status, error) = query(
        loaded,
        "SELECT status, error FROM raw._load_log WHERE table_name = 'olist_orders' "
        "ORDER BY finished_at DESC LIMIT 1",
    )[0]
    assert status == "failed" and "header" in str(error)
