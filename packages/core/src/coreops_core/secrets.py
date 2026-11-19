"""Refuse to run with the placeholder secrets from `.env.example`.

`.env.example` ships obvious placeholders so a fresh clone can start. A real deployment must
replace every one of them. Commands that use a secret call `refuse_placeholders()` at startup,
which raises unless `ALLOW_PLACEHOLDER_SECRETS=true` (only CI sets it, because the CI smoke test
runs on `.env.example` as it is). A test checks this table against `.env.example`, so the two
can't drift apart.
"""

from collections.abc import Mapping

# Variable name -> its placeholder value in .env.example.
PLACEHOLDERS: dict[str, str] = {
    # The owner (superuser) password. It only takes effect when the data volume is first
    # created; on an existing volume, rotate it with ALTER ROLE as well as in .env.
    "POSTGRES_PASSWORD": "change-me",
    "COREOPS_DBT_PASSWORD": "change-me-dbt",
    "COREOPS_APP_PASSWORD": "change-me-app",
    "COREOPS_CHAT_EXEC_PASSWORD": "change-me-chat-exec",
    "COREOPS_CHAT_SUPPORT_PASSWORD": "change-me-chat-support",
    "COREOPS_CHAT_ANALYST_PASSWORD": "change-me-chat-analyst",
    "COREOPS_MIGRATOR_PASSWORD": "change-me-migrator",
    "JWT_SECRET": "change-me-to-a-random-string-of-at-least-32-bytes",
    "DEMO_EXEC_PASSWORD": "change-me-exec-demo",
    "DEMO_ANALYST_PASSWORD": "change-me-analyst-demo",
    "DEMO_SUPPORT_PASSWORD": "change-me-support-demo",
    "DEMO_ADMIN_PASSWORD": "change-me-admin-demo",
    # Phase 4: refused by coreops_core.llm.usable_api_key even with ALLOW_PLACEHOLDER_SECRETS;
    # it turns the chatbot off rather than stopping the API.
    "ANTHROPIC_API_KEY": "change-me",
}


class PlaceholderSecretError(RuntimeError):
    """A secret still has its `.env.example` value. The message names variables, never values."""


def placeholder_names(values: Mapping[str, str | None]) -> list[str]:
    """Names in `values` whose value equals the `.env.example` placeholder for that name.

    A value also counts when it equals any placeholder, so pasting one placeholder into the
    wrong variable (say the app password into the migrator password) is caught as well.
    """
    known = set(PLACEHOLDERS.values())
    return sorted(name for name, value in values.items() if value is not None and value in known)


def refuse_placeholders(values: Mapping[str, str | None], *, allow: bool) -> None:
    """Raise PlaceholderSecretError if any value is a placeholder, unless `allow` is true."""
    if allow:
        return
    names = placeholder_names(values)
    if names:
        raise PlaceholderSecretError(
            "these secrets still have their .env.example placeholder values: "
            + ", ".join(names)
            + ". Set real values in .env (ALLOW_PLACEHOLDER_SECRETS=true is for CI only)."
        )
