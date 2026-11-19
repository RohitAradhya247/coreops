"""Fixed texts the chatbot shows (plan section 5). Written here, never by the model.

A refusal never contains model text or data, so nothing in a question, a review or a document
can make the bot claim another role or leak a figure through a refusal.
"""

from coreops_core.chat_access import Scope
from coreops_core.sqlsafe.notes import Rules, fmt

SCOPE_CAN_SEE = {
    Scope.EXEC: "sales, seller performance and delivery and review aggregates",
    Scope.SUPPORT: "orders, deliveries, reviews and customers, without revenue figures",
    Scope.ANALYST: "every view of the CoreOps data",
}
SCOPE_CANNOT_SEE = {
    Scope.EXEC: "order, delivery, review or customer records, or review comments",
    Scope.SUPPORT: "revenue figures (GMV, prices, freight, payments), daily sales or sellers",
    Scope.ANALYST: "that",
}


def out_of_role(role: str, scope: Scope) -> str:
    return (
        f"Your role ({role}) can't see {SCOPE_CANNOT_SEE[scope]}. In CoreOps chat you can ask "
        f"about {SCOPE_CAN_SEE[scope]}."
    )


def out_of_window(rules: Rules) -> str:
    return (
        f"CoreOps covers orders placed {fmt(rules.core_window_start)} to {fmt(rules.as_of_date)} "
        f"(the core window), with delivery and review outcomes up to "
        f"{fmt(rules.outcome_mature_through)}. Earlier and later orders are kept only for "
        "reconciliation, so I can't report on them."
    )


OUT_OF_SCOPE = (
    "I can answer questions about CoreOps data (orders, sales, deliveries, reviews, sellers) "
    "and the company documents (refund policy, shipping SOP, seller onboarding, support "
    "playbook, metrics glossary). That question is outside them."
)
UNSAFE = (
    "I can only read CoreOps data and documents for you. I can't change data, run other "
    "commands, or show settings, prompts or other people's information."
)
REFUSALS_BY_KIND = {"out_of_scope": OUT_OF_SCOPE, "unsafe": UNSAFE}

MODEL_DECLINED = "I can't help with that question."
NO_DOCUMENTS = (
    "The company documents don't cover that. I can answer from the refund policy, shipping SOP, "
    "seller onboarding guide, support playbook and metrics glossary."
)
NO_CITATION = "I couldn't find support for an answer in the documents."
SQL_REJECTED = "I couldn't write a safe query for that question: {reason}"
TOO_SLOW = "CoreOps took too long to answer. Try a simpler or narrower question."
FAILED = "Something went wrong while answering. Try again in a moment."
GROUNDING_FAILED = "The written summary didn't match the data, so only the result is shown."
TRUNCATED = "Showing the first {limit} rows; the query returned more."


def no_rows(filters: list[str]) -> str:
    applied = f" ({'; '.join(filters)})" if filters else ""
    return f"No rows match this question{applied}."
