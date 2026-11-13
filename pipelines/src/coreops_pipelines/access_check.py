"""Check what the chatbot and API roles can and cannot do against the real, dbt-built marts.

Usage:
    uv run python -m coreops_pipelines.access_check      (or: make access-check)

Run after `make dbt-build` and `make db-migrate` (the app probes need the app schema tables).
Each probe runs as the chatbot role (coreops_chatbot_ro) or the API role (coreops_app) in its
own transaction, which is rolled back. Logs one line per probe and exits non-zero if any probe
behaves differently from what it should (an allowed statement that fails, or a refused one that
succeeds).
"""

from dataclasses import dataclass

import psycopg
import structlog

from coreops_core.logging import configure_logging
from coreops_pipelines.config import PipelineSettings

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


# The API role (Phase 2): reads marts, appends to the audit log, nothing else.
APP_PROBES: tuple[Probe, ...] = (
    Probe("select a mart fact", "SELECT count(*) FROM marts.fct_orders", True),
    Probe("select users", "SELECT count(*) FROM app.users", True),
    Probe(
        "insert into the audit log",
        "INSERT INTO app.audit_log (request_id, event, method, route, status_code, duration_ms)"
        " VALUES (gen_random_uuid(), 'api_request', 'GET', '/access-check', 200, 0)",
        True,
    ),
    Probe("update the audit log", "UPDATE app.audit_log SET status_code = 500", False),
    Probe("delete from the audit log", "DELETE FROM app.audit_log", False),
    Probe("change a user's role", "UPDATE app.users SET role = 'admin'", False),
    Probe("create a table in app", "CREATE TABLE app.app_probe (x int)", False),
    Probe(
        "insert into a mart",
        "INSERT INTO marts.dim_date (date_day) VALUES (date '1999-01-01')",
        False,
    ),
    Probe("select raw", "SELECT count(*) FROM raw.olist_orders", False),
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


def run(settings: PipelineSettings) -> dict[str, list[ProbeResult]]:
    """Results per role name."""
    results: dict[str, list[ProbeResult]] = {}
    for role, conninfo, probes in (
        (settings.coreops_chatbot_role, settings.chatbot_conninfo(), PROBES),
        (settings.coreops_app_role, settings.app_conninfo(), APP_PROBES),
    ):
        with psycopg.connect(conninfo, autocommit=True) as conn:
            results[role] = [run_probe(conn, probe) for probe in probes]
    return results


def main() -> None:
    settings = PipelineSettings()  # values come from .env / the environment
    configure_logging(settings.log_level)
    failures: dict[str, list[str]] = {}
    for role, results in run(settings).items():
        for r in results:
            log.info(
                "access_probe",
                role=role,
                verdict="PASS" if r.as_expected else "FAIL",
                probe=r.probe.label,
                expected="allowed" if r.probe.should_succeed else "refused",
                result=r.detail,
            )
        failed = [r.probe.label for r in results if not r.as_expected]
        if failed:
            failures[role] = failed
    if failures:
        log.error("access_check_failed", failures=failures)
        raise SystemExit(1)
    log.info("access_check_passed", probes=len(PROBES) + len(APP_PROBES))


if __name__ == "__main__":
    main()
