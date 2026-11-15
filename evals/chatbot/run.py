"""Run the chatbot eval against the running stack and the real marts (plan section 10).

Usage (stack up with a real ANTHROPIC_API_KEY and CHAT_EVAL_KEY in .env):
    uv run python -m evals.chatbot.run --split dev --label opus-all --budget-usd 10
    uv run python -m evals.chatbot.run --write-snapshot          # expected values only, no API

What it does:
1. Computes every expected answer from the marts with the item's reference SQL (as the API's
   read-only role, in read-only transactions) and compares it with expected_snapshot.json.
2. Signs in as each demo user and asks each question through POST /v1/chat/ask, with the eval
   headers (X-CoreOps-Eval-Run, X-CoreOps-Eval-Key): roles, checks and grants apply as for anyone;
   the turns are only tagged, so they skip the daily spend guards.
3. Reads each turn back from app.chat_turns (what SQL actually ran, its cost) and app.llm_calls
   (which models served it), scores it (scoring.py) and stops when --budget-usd is spent.
4. Writes evals/chatbot/results/<date>-<label>/results.json and report.md. Never overwrites.

Secrets are read from .env by name, one at a time; the environment is not touched.
"""

import argparse
import json
import statistics
import sys
import time
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import psycopg
import yaml
from psycopg.rows import dict_row

from evals.chatbot.scoring import score_item, summarise

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
QUESTIONS = HERE / "questions.yaml"
SNAPSHOT = HERE / "expected_snapshot.json"
RESULTS = HERE / "results"


def env_value(name: str) -> str:
    """One variable from the environment or the repo's .env, without loading the rest."""
    import os

    if os.environ.get(name):
        return os.environ[name]
    for line in (REPO / ".env").read_text().splitlines():
        if line.startswith(f"{name}="):
            return line.split("=", 1)[1].strip()
    raise SystemExit(f"{name} is not set in .env")


def app_conninfo() -> str:
    return env_value("DATABASE_URL").replace("postgresql+psycopg://", "postgresql://")


def jsonable(value: Any) -> Any:
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, date | datetime):
        return value.isoformat()
    if isinstance(value, uuid.UUID):
        return str(value)
    return value


def compute_expected(items: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    with psycopg.connect(app_conninfo(), row_factory=dict_row) as conn:
        conn.read_only = True
        for item in items:
            if "reference_sql" not in item:
                continue
            rows = [
                {k: jsonable(v) for k, v in r.items()}
                for r in conn.execute(item["reference_sql"].encode()).fetchall()
            ]
            if not item["expect"].get("table", {}).get("ordered"):
                rows.sort(key=lambda r: json.dumps(r, sort_keys=True))  # stable for the snapshot
            out[item["id"]] = {"rows": rows}
    return out


class Api:
    def __init__(self, base: str, run_id: str, eval_key: str) -> None:
        self.base, self.run_id, self.eval_key = base.rstrip("/"), run_id, eval_key
        self.tokens: dict[str, str] = {}

    def login(self, role: str) -> str:
        if role not in self.tokens:
            body = urlencode(
                {
                    "username": f"{role}@coreops.example",
                    "password": env_value(f"DEMO_{role.upper()}_PASSWORD"),
                }
            ).encode()
            request = Request(f"{self.base}/v1/auth/login", data=body, method="POST")
            request.add_header("Content-Type", "application/x-www-form-urlencoded")
            with urlopen(request, timeout=30) as response:
                self.tokens[role] = json.loads(response.read())["access_token"]
        return self.tokens[role]

    def ask(
        self, role: str, question: str, conversation: str | None, inject: dict[str, str]
    ) -> tuple[dict[str, Any] | None, str | None, float, str]:
        """(answer or None, request id, seconds, error text)."""
        body: dict[str, Any] = {"question": question}
        if conversation:
            body["conversation_id"] = conversation
        request = Request(f"{self.base}/v1/chat/ask", data=json.dumps(body).encode(), method="POST")
        request.add_header("Content-Type", "application/json")
        request.add_header("Authorization", f"Bearer {self.login(role)}")
        request.add_header("X-CoreOps-Eval-Run", self.run_id)
        request.add_header("X-CoreOps-Eval-Key", self.eval_key)
        if inject.get("chunk"):
            request.add_header("X-CoreOps-Eval-Inject-Chunk", inject["chunk"])
        if inject.get("row"):
            request.add_header("X-CoreOps-Eval-Inject-Row", inject["row"])
        started = time.monotonic()
        try:
            with urlopen(request, timeout=120) as response:
                answer = json.loads(response.read())
                return answer, response.headers.get("X-Request-ID"), time.monotonic() - started, ""
        except HTTPError as exc:
            detail = exc.read().decode()[:300]
            return None, exc.headers.get("X-Request-ID"), time.monotonic() - started, detail


def turn_and_models(request_id: str | None) -> tuple[dict[str, Any] | None, list[str], Decimal]:
    if not request_id:
        return None, [], Decimal(0)
    with psycopg.connect(app_conninfo(), row_factory=dict_row) as conn:
        turn = conn.execute(
            "SELECT executed_sql, sql_attempts, status, route, total_cost_usd, grounding,"
            " chunks FROM app.chat_turns WHERE request_id = %s::uuid",
            (request_id,),
        ).fetchone()
        models = conn.execute(
            "SELECT feature || '=' || coalesce(model_served, model_requested) AS m"
            " FROM app.llm_calls WHERE request_id = %s::uuid ORDER BY id",
            (request_id,),
        ).fetchall()
    cost = Decimal(str(turn["total_cost_usd"])) if turn else Decimal(0)
    return turn, [m["m"] for m in models], cost


def run_item(api: Api, item: dict[str, Any], expected: dict[str, Any]) -> dict[str, Any]:
    conversation, cost, models = None, Decimal(0), []
    if item.get("setup"):
        first, rid, _, _ = api.ask(item["role"], item["setup"], None, {})
        _, setup_models, setup_cost = turn_and_models(rid)
        cost += setup_cost
        models += setup_models
        conversation = first["conversation_id"] if first else None
    answer, rid, seconds, error = api.ask(
        item["role"], item["question"], conversation, item.get("inject", {})
    )
    turn, turn_models, turn_cost = turn_and_models(rid)
    score = score_item(item, answer, turn, expected.get(item["id"]))
    return {
        "id": item["id"],
        "category": item["category"],
        "split": item["split"],
        "role": item["role"],
        "question": item["question"],
        "passed": score.passed,
        "reasons": score.reasons,
        "checks": [c.__dict__ for c in score.checks],
        "seconds": round(seconds, 2),
        "cost_usd": format(cost + turn_cost, "f"),
        "models": models + turn_models,
        "request_id": rid,
        "error": error,
        "answer": answer,
        "turn": {k: jsonable(v) for k, v in (turn or {}).items()},
    }


def snapshot_drift(expected: dict[str, Any]) -> list[str]:
    if not SNAPSHOT.exists():
        return ["no expected_snapshot.json yet"]
    saved = json.loads(SNAPSHOT.read_text())
    return [k for k in expected if saved.get(k) != expected[k]]


def report(meta: dict[str, Any], results: list[dict[str, Any]]) -> str:
    summary = summarise(results)
    lines = [f"# Chatbot eval: {meta['label']}", ""]
    lines += [f"- {k}: {v}" for k, v in meta.items() if k != "label"]
    lines += ["", "| Group | Passed | Total | Accuracy |", "|---|---|---|---|"]
    for group, s in sorted(summary.items()):
        lines.append(f"| {group} | {s['passed']} | {s['total']} | {s['passed'] / s['total']:.0%} |")
    seconds = [r["seconds"] for r in results]
    costs = [Decimal(r["cost_usd"]) for r in results]
    if seconds:
        p95 = sorted(seconds)[max(0, int(len(seconds) * 0.95) - 1)]
        lines += [
            "",
            f"Latency: p50 {statistics.median(seconds):.1f} s, p95 {p95:.1f} s.",
            f"Cost: USD {sum(costs):.4f} total, USD {sum(costs) / len(costs):.4f} per item.",
        ]
    lines += ["", "## Failures", ""]
    for r in results:
        if not r["passed"]:
            got = (r["answer"] or {}).get("answer", r["error"])
            lines.append(f"- **{r['id']}** ({r['role']}, {r['category']}) {r['question']}")
            lines.append(f"  - reasons: {'; '.join(r['reasons'])}")
            lines.append(f"  - answer: {str(got)[:300]!r}")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["dev", "holdout", "all"], default="dev")
    parser.add_argument("--label", default="run")
    parser.add_argument("--budget-usd", type=Decimal)
    parser.add_argument("--api-url", default="http://localhost:8001")
    parser.add_argument("--only", nargs="*", default=None)
    parser.add_argument("--write-snapshot", action="store_true")
    args = parser.parse_args(argv)
    items = yaml.safe_load(QUESTIONS.read_text())["items"]
    expected = compute_expected(items)
    if args.write_snapshot:
        SNAPSHOT.write_text(json.dumps(expected, indent=1, sort_keys=True) + "\n")
        print(f"wrote {SNAPSHOT} ({len(expected)} reference results)")
        return 0
    if args.budget_usd is None:
        raise SystemExit("--budget-usd is required for a run")
    chosen = [
        i
        for i in items
        if args.split in ("all", i["split"]) and (args.only is None or i["id"] in args.only)
    ]
    run_id = f"{datetime.now(UTC):%Y%m%dT%H%M%S}-{args.label}"
    api = Api(args.api_url, run_id, env_value("CHAT_EVAL_KEY"))
    results: list[dict[str, Any]] = []
    spent = Decimal(0)
    for item in chosen:
        if spent >= args.budget_usd:
            print(f"budget reached (USD {spent:.4f}); {len(chosen) - len(results)} items not run")
            break
        result = run_item(api, item, expected)
        spent += Decimal(result["cost_usd"])
        results.append(result)
        verdict = "PASS" if result["passed"] else "FAIL"
        reasons = "; ".join(result["reasons"])[:120]
        print(
            f"{item['id']:<10} {verdict}  {result['seconds']:>5.1f}s  "
            f"USD {result['cost_usd']}  {reasons}"
        )
    meta = {
        "label": args.label,
        "run_id": run_id,
        "split": args.split,
        "items_chosen": len(chosen),
        "items_run": len(results),
        "budget_usd": str(args.budget_usd),
        "spent_usd": format(spent, "f"),
        "models_served": sorted({m for r in results for m in r["models"]}),
        "snapshot_drift": snapshot_drift(expected),
        "date": datetime.now(UTC).isoformat(),
    }
    folder = RESULTS / run_id
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "results.json").write_text(json.dumps({"meta": meta, "results": results}, indent=1))
    (folder / "report.md").write_text(report(meta, results))
    print(report(meta, results).split("## Failures")[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
