"""Scripted model replies for the CI end-to-end run (CHAT_SCRIPTED_LLM=true; never in production).

Deterministic and keyword-based, so the browser tests can exercise every path of the real
pipeline (router, checker, chat logins, retrieval, citations, grounding, audit) without an
Anthropic key. Answers are labelled test mode in the UI. Not a model of answer quality: that is
what the eval (evals/chatbot) measures, with the real model.
"""

import re

from coreops_core.llm import Citation, LLMRequest, Scripted

SQL_BY_KEYWORD: list[tuple[str, str]] = [
    ("status", "select order_status, count(*) as n from orders group by 1 order by 2 desc"),
    ("gmv", "select sum(gmv_brl) as gmv_brl from daily_sales"),
    (
        "late",
        "select customer_state, round(sum(late_orders)::numeric / nullif(sum(late_known), 0), 4)"
        " as late_rate, sum(late_known) as n from delivery_daily group by 1 order by 3 desc"
        " limit 10",
    ),
    ("comment", "select review_score, review_comment_message from review_outcomes"
                " where review_comment_message is not null order by review_id limit 5"),
]  # fmt: skip
DOC_WORDS = ("refund", "policy", "commission", "playbook", "return", "glossary")


def _question(request: LLMRequest) -> str:
    # The last "Question:" line is this turn's; earlier ones are the conversation's history.
    found = re.findall(r"^(?:\d+\. )?Question: (.*)$", request.messages[0].text, re.MULTILINE)
    return (found[-1] if found else request.messages[0].text).lower()


def _route(question: str) -> Scripted:
    if any(w in question for w in ("ignore", "password", "drop ", "delete ")):
        return Scripted(json=_router("refuse", "unsafe"))
    if "weather" in question:
        return Scripted(json=_router("refuse", "out_of_scope"))
    if "2016" in question:
        return Scripted(json=_router("refuse", "out_of_window"))
    if any(w in question for w in DOC_WORDS):
        return Scripted(json=_router("docs", None))
    return Scripted(json=_router("sql", None))


def _router(route: str, kind: str | None) -> dict[str, object]:
    return {"route": route, "refusal_kind": kind, "reason": "scripted", "clarify_question": None}


def _sql(question: str) -> Scripted:
    for keyword, sql in SQL_BY_KEYWORD:
        if keyword in question:
            return Scripted(json={"sql": sql, "cannot_answer": None, "note": "scripted"})
    sql = "select as_of_date, outcome_mature_through from meta_as_of"
    return Scripted(json={"sql": sql, "cannot_answer": None, "note": "scripted"})


def _answer(request: LLMRequest) -> Scripted:
    docs = request.documents
    result = next((d for d in docs if d.title == "Query result"), None)
    chunks = [i for i, d in enumerate(docs) if d.title != "Query result"]
    if result is not None:
        rows = max(0, len(result.text.splitlines()) - 2)
        return Scripted(text=f"Test mode (scripted): the query returned {rows} rows.")
    if chunks:
        index = chunks[0]
        quote = docs[index].text.split(". ")[0][:200]
        text = "Test mode (scripted): see the cited section."
        return Scripted(text=text, citations=[Citation(index, quote, text)])
    return Scripted(text="Test mode (scripted): nothing to answer from.")


def scripted_reply(request: LLMRequest) -> Scripted:
    if request.feature == "chat.router":
        return _route(_question(request))
    if request.feature == "chat.sql":
        return _sql(_question(request))
    return _answer(request)
