"""Check what the chat logins and the API role can and cannot do against the dbt-built schemas.

Usage:
    uv run python -m coreops_pipelines.access_check      (or: make access-check)

Run after `make dbt-build` and `make db-migrate` (the app probes need the app schema tables).
Each probe runs as one of the chatbot's three logins (coreops_chat_exec / _support / _analyst)
or the API role (coreops_app) in its own transaction, which is rolled back. The chat probes are
generated from coreops_core.chat_access, so every granted column is read and every view or column
a scope may not see is tried and must be refused (docs/plans/phase-4.md, section 1). Logs one
line per probe and exits non-zero if any probe behaves differently from what it should.
"""

from dataclasses import dataclass

import psycopg
import structlog

from coreops_core.chat_access import VIEWS, Scope, visible_columns
from coreops_core.db_roles import RoleNames
from coreops_core.logging import configure_logging
from coreops_pipelines.config import PipelineSettings
from coreops_pipelines.roles import role_names

log = structlog.get_logger(__name__)


@dataclass(frozen=True)
class Probe:
    label: str
    statement: str
    should_succeed: bool


def chat_probes(scope: Scope, names: RoleNames) -> tuple[Probe, ...]:
    """Everything one chat login must be able to do, and everything it must be refused."""
    probes: list[Probe] = []
    for view in VIEWS:
        granted = {c.name for c in visible_columns(view, scope)}
        for column in view.columns:
            allowed = column.name in granted
            probes.append(
                Probe(
                    f"{'read' if allowed else 'refused'} chat.{view.name}.{column.name}",
                    f"SELECT count({column.name}) FROM chat.{view.name}",
                    allowed,
                )
            )
        if granted and granted != {c.name for c in view.columns}:
            # SELECT * would read the ungranted columns too.
            probes.append(
                Probe(f"select * from chat.{view.name}", f"SELECT * FROM chat.{view.name}", False)
            )
    others = [n for s, n in names.chat_roles().items() if s is not scope]
    first = VIEWS[0]
    probes += [
        Probe("unqualified name resolves to chat", f"SELECT count(*) FROM {first.name}", True),
        Probe("select a mart", "SELECT count(*) FROM marts.fct_orders", False),
        Probe("select meta in marts", "SELECT as_of_date FROM marts.meta_as_of", False),
        Probe("select app users", "SELECT count(*) FROM app.users", False),
        Probe("select raw", "SELECT count(*) FROM raw.olist_orders", False),
        Probe("select staging", "SELECT count(*) FROM staging.stg_olist__orders", False),
        Probe(
            "insert into a chat view",
            f"INSERT INTO chat.{first.name} (as_of_date) VALUES (date '1999-01-01')",
            False,
        ),
        Probe("create a table in chat", "CREATE TABLE chat.chat_probe (x int)", False),
        Probe("create a temp table", "CREATE TEMP TABLE chat_probe (x int)", False),
        Probe(f"set role to {others[0]}", f'SET ROLE "{others[0]}"', False),
        Probe(
            f"set_config role to {others[-1]}",
            f"SELECT set_config('role', '{others[-1]}', false)",
            False,
        ),
        Probe(
            "session is read-only",
            "SELECT 1 WHERE current_setting('transaction_read_only') = 'on'",
            True,
        ),
        Probe("run past the 10 s statement timeout", "SELECT pg_sleep(11)", False),
    ]
    return tuple(probes)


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
    names = role_names(settings)
    plan: list[tuple[str, str, tuple[Probe, ...]]] = [
        (role, settings.chat_conninfo(scope.value), chat_probes(scope, names))
        for scope, role in names.chat_roles().items()
    ]
    plan.append((settings.coreops_app_role, settings.app_conninfo(), APP_PROBES))
    results: dict[str, list[ProbeResult]] = {}
    for role, conninfo, probes in plan:
        with psycopg.connect(conninfo, autocommit=True) as conn:
            results[role] = [run_probe(conn, probe) for probe in probes]
    return results


def main() -> None:
    settings = PipelineSettings()  # values come from .env / the environment
    configure_logging(settings.log_level)
    failures: dict[str, list[str]] = {}
    total = 0
    for role, results in run(settings).items():
        total += len(results)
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
    log.info("access_check_passed", probes=total)


if __name__ == "__main__":
    main()
