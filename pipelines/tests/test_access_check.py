"""Tests for the chatbot access check: verdict logic and probe coverage. The DB run is in CI."""

from coreops_pipelines.access_check import PROBES, Probe, ProbeResult


def test_verdict_compares_outcome_with_expectation() -> None:
    allowed = Probe("read", "SELECT 1", should_succeed=True)
    refused = Probe("write", "INSERT ...", should_succeed=False)
    assert ProbeResult(allowed, succeeded=True, detail="ok").as_expected
    assert not ProbeResult(allowed, succeeded=False, detail="denied").as_expected
    assert ProbeResult(refused, succeeded=False, detail="denied").as_expected
    assert not ProbeResult(refused, succeeded=True, detail="ok").as_expected


def test_probes_cover_reads_writes_and_every_non_mart_schema() -> None:
    allowed = [p for p in PROBES if p.should_succeed]
    refused = [p for p in PROBES if not p.should_succeed]
    assert allowed and all("FROM marts." in p.statement for p in allowed)
    refused_sql = " ".join(p.statement for p in refused)
    for schema in ("raw.", "staging.", "intermediate."):
        assert schema in refused_sql
    assert "INSERT INTO marts." in refused_sql
    assert "CREATE TABLE marts." in refused_sql
