"""Check what the chatbot role can and cannot do against the real, dbt-built marts.

Usage:
    uv run python -m coreops_pipelines.access_check      (or: make access-check)

Run after `make dbt-build`. Each probe runs as coreops_chatbot_ro in its own
transaction, which is rolled back. Logs one line per probe and exits non-zero
if any probe behaves differently from what it should (a SELECT on a mart that
fails, or a write or a read outside marts that succeeds).
"""

from dataclasses import dataclass

import psycopg
import structlog

from coreops_core.logging import configure_logging
from coreops_pipelines.config import PipelineSettings
from coreops_pipelines.roles import CHATBOT_ROLE

log = structlog.get_logger(__name__)


@dataclass(frozen=True)
class Probe:
    label: str
    statement: str
    should_succeed: bool


PROBES: tuple[Probe, ...] = (
    Probe("select a mart fact", "SELECT count(*) FROM marts.fct_orders", True),
    Probe("select meta_as_of", "SELECT as_of_date FROM marts.meta_as_of", True),
    Probe(
        "insert into a mart",
        "INSERT INTO marts.dim_date (date_day) VALUES (date '1999-01-01')",
        False,
    ),
    Probe("create a table in marts", "CREATE TABLE marts.chatbot_probe (x int)", False),
    Probe("select raw", "SELECT count(*) FROM raw.olist_orders", False),
    Probe("select staging", "SELECT count(*) FROM staging.stg_olist__orders", False),
    Probe("select intermediate", "SELECT count(*) FROM intermediate.int_orders__windowed", False),
)


@dataclass(frozen=True)
class ProbeResult:
    probe: Probe
    succeeded: bool
    detail: str

    @property
    def as_expected(self) -> bool:
        return self.succeeded == self.probe.should_succeed


def run_probe(conn: psycopg.Connection[tuple[object, ...]], probe: Probe) -> ProbeResult:
    """Run one statement in a transaction that is always rolled back."""
    try:
        with conn.transaction(force_rollback=True):
            cursor = conn.execute(probe.statement)
            detail = f"ok {cursor.fetchone()}" if cursor.description else "ok"
        return ProbeResult(probe, True, detail)
    except psycopg.Error as exc:
        lines = str(exc).strip().splitlines()
        return ProbeResult(probe, False, lines[0] if lines else type(exc).__name__)


def run(settings: PipelineSettings) -> list[ProbeResult]:
    conninfo = settings.conninfo(CHATBOT_ROLE, settings.coreops_chatbot_password)
    with psycopg.connect(conninfo, autocommit=True) as conn:
        return [run_probe(conn, probe) for probe in PROBES]


def main() -> None:
    settings = PipelineSettings()  # values come from .env / the environment
    configure_logging(settings.log_level)
    results = run(settings)
    for r in results:
        log.info(
            "access_probe",
            verdict="PASS" if r.as_expected else "FAIL",
            probe=r.probe.label,
            expected="allowed" if r.probe.should_succeed else "refused",
            result=r.detail,
        )
    failures = [r.probe.label for r in results if not r.as_expected]
    if failures:
        log.error("access_check_failed", role=CHATBOT_ROLE, failures=failures)
        raise SystemExit(1)
    log.info("access_check_passed", role=CHATBOT_ROLE, probes=len(results))


if __name__ == "__main__":
    main()
