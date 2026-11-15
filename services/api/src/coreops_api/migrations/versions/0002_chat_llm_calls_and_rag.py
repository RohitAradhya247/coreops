"""Chatbot tables (Phase 4): LLM call log, chat turns, document chunks.

Revision ID: 0002
Revises: 0001

- app.llm_calls   one row per LLM call: who, which feature, model, tokens, cost (ready for the
                  Phase 5 cost page). Append-only.
- app.chat_turns  one row per chatbot question: the question, route, every SQL attempt and its
                  check, what ran, documents used, the answer, citations, rules applied, status.
                  Append-only. Joined to app.audit_log and app.llm_calls by request_id.
- rag.documents, rag.chunks  the synthetic company documents, chunked and embedded
                  (bge-small-en-v1.5, 384 dimensions), written by `make rag-index` as the migrator.
See docs/plans/phase-4.md, sections 4, 7 and 9.
"""

from alembic import context, op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

EMBEDDING_DIMENSIONS = 384
FEATURES = ("chat.router", "chat.sql", "chat.answer")
CALL_STATUSES = ("ok", "error", "timeout", "refusal")
ROUTES = ("sql", "docs", "both", "refuse", "clarify")
TURN_STATUSES = (
    "answered",  # an answer was shown
    "refused",  # a fixed refusal template (out of role, window or scope; unsafe)
    "clarify",  # a question back to the user
    "sql_rejected",  # the checker refused both attempts
    "failed",  # timeout, database or model failure: a plain failure message
)


def _quoted_app_role() -> str:
    role: str = context.config.attributes["app_role"]
    return '"' + role.replace('"', '""') + '"'


def _sql_list(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in values)


def upgrade() -> None:
    app = _quoted_app_role()
    op.execute(
        """
        CREATE FUNCTION app.refuse_update_delete() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION '% is append-only: % refused', TG_TABLE_NAME, TG_OP
                USING ERRCODE = 'insufficient_privilege';
        END
        $$
        """
    )
    op.execute(
        f"""
        CREATE TABLE app.llm_calls (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            occurred_at timestamptz NOT NULL DEFAULT now(),
            request_id uuid NOT NULL,
            chat_turn_id uuid,
            user_id uuid,
            role text,
            feature text NOT NULL CHECK (feature IN ({_sql_list(FEATURES)})),
            provider text NOT NULL,
            model_requested text NOT NULL,
            model_served text,
            input_tokens integer NOT NULL DEFAULT 0 CHECK (input_tokens >= 0),
            output_tokens integer NOT NULL DEFAULT 0 CHECK (output_tokens >= 0),
            cache_creation_input_tokens integer NOT NULL DEFAULT 0,
            cache_read_input_tokens integer NOT NULL DEFAULT 0,
            cost_usd numeric(12, 6) NOT NULL DEFAULT 0 CHECK (cost_usd >= 0),
            latency_ms double precision NOT NULL,
            status text NOT NULL CHECK (status IN ({_sql_list(CALL_STATUSES)})),
            stop_reason text,
            attempt smallint NOT NULL DEFAULT 1,
            provider_request_id text,
            eval_run text
        )
        """
    )
    op.execute("CREATE INDEX llm_calls_occurred_at ON app.llm_calls (occurred_at)")
    op.execute("CREATE INDEX llm_calls_user ON app.llm_calls (user_id, occurred_at)")
    op.execute("CREATE INDEX llm_calls_request ON app.llm_calls (request_id)")
    op.execute(
        f"""
        CREATE TABLE app.chat_turns (
            id uuid PRIMARY KEY,
            occurred_at timestamptz NOT NULL DEFAULT now(),
            request_id uuid NOT NULL UNIQUE,
            conversation_id uuid NOT NULL,
            user_id uuid NOT NULL,
            user_email text NOT NULL,
            role text NOT NULL,
            scope text NOT NULL,
            question text NOT NULL CHECK (length(question) <= 2000),
            route text CHECK (route IN ({_sql_list(ROUTES)})),
            refusal_kind text,
            sql_attempts jsonb NOT NULL DEFAULT '[]'::jsonb,
            executed_sql text,
            views_used text[] NOT NULL DEFAULT '{{}}',
            row_count integer,
            truncated boolean,
            db_ms double precision,
            chunks jsonb NOT NULL DEFAULT '[]'::jsonb,
            answer text CHECK (length(answer) <= 20000),
            citations jsonb NOT NULL DEFAULT '[]'::jsonb,
            rules_applied jsonb NOT NULL DEFAULT '[]'::jsonb,
            grounding jsonb,
            status text NOT NULL CHECK (status IN ({_sql_list(TURN_STATUSES)})),
            error_code text,
            total_cost_usd numeric(12, 6) NOT NULL DEFAULT 0,
            duration_ms double precision NOT NULL,
            eval_run text
        )
        """
    )
    op.execute("CREATE INDEX chat_turns_user ON app.chat_turns (user_id, occurred_at)")
    op.execute(
        "CREATE INDEX chat_turns_conversation ON app.chat_turns (conversation_id, occurred_at)"
    )
    for table in ("llm_calls", "chat_turns"):
        op.execute(
            f"CREATE TRIGGER {table}_no_update_delete BEFORE UPDATE OR DELETE ON app.{table} "
            "FOR EACH ROW EXECUTE FUNCTION app.refuse_update_delete()"
        )
        op.execute(
            f"CREATE TRIGGER {table}_no_truncate BEFORE TRUNCATE ON app.{table} "
            "FOR EACH STATEMENT EXECUTE FUNCTION app.refuse_update_delete()"
        )
        op.execute(f"GRANT SELECT, INSERT ON app.{table} TO {app}")
    op.execute(
        """
        CREATE TABLE rag.documents (
            doc_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            slug text NOT NULL UNIQUE,
            title text NOT NULL,
            version text NOT NULL,
            content_sha256 text NOT NULL,
            synthetic boolean NOT NULL,
            body text NOT NULL,
            indexed_at timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        f"""
        CREATE TABLE rag.chunks (
            chunk_id text PRIMARY KEY,
            doc_id bigint NOT NULL REFERENCES rag.documents (doc_id) ON DELETE CASCADE,
            section_path text NOT NULL,
            anchor text NOT NULL,
            ordinal integer NOT NULL,
            text text NOT NULL,
            token_count integer NOT NULL,
            embedding vector({EMBEDDING_DIMENSIONS}) NOT NULL,
            tsv tsvector GENERATED ALWAYS AS (to_tsvector('english', text)) STORED
        )
        """
    )
    op.execute(
        "CREATE INDEX chunks_embedding ON rag.chunks USING hnsw (embedding vector_cosine_ops)"
    )
    op.execute("CREATE INDEX chunks_tsv ON rag.chunks USING gin (tsv)")
    op.execute(f"GRANT SELECT ON rag.documents, rag.chunks TO {app}")


def downgrade() -> None:
    op.execute("DROP TABLE rag.chunks")
    op.execute("DROP TABLE rag.documents")
    op.execute("DROP TABLE app.chat_turns")
    op.execute("DROP TABLE app.llm_calls")
    op.execute("DROP FUNCTION app.refuse_update_delete()")
