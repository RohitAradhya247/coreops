"""Users and the append-only audit log.

Revision ID: 0001
Revises:
"""

from alembic import context, op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

ROLES = ("exec", "analyst", "support", "admin")
EVENTS = (
    "api_request",
    "login_succeeded",
    "login_failed",
    "login_rate_limited",
    "auth_failed",
    "access_denied",
)


def _quoted_app_role() -> str:
    role: str = context.config.attributes["app_role"]
    return '"' + role.replace('"', '""') + '"'


def _sql_list(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in values)


def upgrade() -> None:
    app = _quoted_app_role()
    op.execute(
        f"""
        CREATE TABLE app.users (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            email text NOT NULL UNIQUE
                CHECK (email = lower(email) AND length(email) BETWEEN 3 AND 254),
            role text NOT NULL CHECK (role IN ({_sql_list(ROLES)})),
            password_hash text NOT NULL,
            is_active boolean NOT NULL DEFAULT true,
            created_at timestamptz NOT NULL DEFAULT now(),
            last_login_at timestamptz
        )
        """
    )
    # No foreign key to users: audit rows must outlive any change to the users table.
    op.execute(
        f"""
        CREATE TABLE app.audit_log (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            occurred_at timestamptz NOT NULL DEFAULT now(),
            request_id uuid NOT NULL,
            event text NOT NULL CHECK (event IN ({_sql_list(EVENTS)})),
            user_id uuid,
            user_email text,
            role text,
            method text NOT NULL,
            route text NOT NULL,
            path_params jsonb NOT NULL DEFAULT '{{}}'::jsonb,
            query_params jsonb NOT NULL DEFAULT '{{}}'::jsonb,
            status_code smallint NOT NULL,
            duration_ms double precision NOT NULL,
            client_ip inet,
            user_agent text CHECK (length(user_agent) <= 256)
        )
        """
    )
    op.execute("CREATE INDEX audit_log_occurred_at ON app.audit_log (occurred_at)")
    op.execute("CREATE INDEX audit_log_user ON app.audit_log (user_id, occurred_at)")
    op.execute(
        "CREATE INDEX audit_log_login_by_email ON app.audit_log (event, user_email, occurred_at)"
    )
    op.execute(
        "CREATE INDEX audit_log_login_by_ip ON app.audit_log (event, client_ip, occurred_at)"
    )
    # Append-only, even for the owner: any UPDATE, DELETE or TRUNCATE raises.
    op.execute(
        """
        CREATE FUNCTION app.audit_log_is_append_only() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'app.audit_log is append-only: % refused', TG_OP
                USING ERRCODE = 'insufficient_privilege';
        END
        $$
        """
    )
    op.execute(
        "CREATE TRIGGER audit_log_no_update_delete BEFORE UPDATE OR DELETE ON app.audit_log "
        "FOR EACH ROW EXECUTE FUNCTION app.audit_log_is_append_only()"
    )
    op.execute(
        "CREATE TRIGGER audit_log_no_truncate BEFORE TRUNCATE ON app.audit_log "
        "FOR EACH STATEMENT EXECUTE FUNCTION app.audit_log_is_append_only()"
    )
    # The API role: read users and stamp last_login_at; append to and read the audit log.
    op.execute(f"GRANT SELECT ON app.users TO {app}")
    op.execute(f"GRANT UPDATE (last_login_at) ON app.users TO {app}")
    op.execute(f"GRANT SELECT, INSERT ON app.audit_log TO {app}")


def downgrade() -> None:
    op.execute("DROP TABLE app.audit_log")
    op.execute("DROP FUNCTION app.audit_log_is_append_only()")
    op.execute("DROP TABLE app.users")
