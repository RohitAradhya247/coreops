"""SQLAlchemy Core definitions of the app-schema tables (created by the Alembic migrations)."""

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    Integer,
    MetaData,
    SmallInteger,
    Table,
    Text,
)
from sqlalchemy.dialects.postgresql import INET, JSONB, UUID

metadata = MetaData(schema="app")

users = Table(
    "users",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("email", Text, nullable=False),
    Column("role", Text, nullable=False),
    Column("password_hash", Text, nullable=False),
    Column("is_active", Boolean, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("last_login_at", DateTime(timezone=True)),
)

audit_log = Table(
    "audit_log",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("occurred_at", DateTime(timezone=True), nullable=False),
    Column("request_id", UUID(as_uuid=True), nullable=False),
    Column("event", Text, nullable=False),
    Column("user_id", UUID(as_uuid=True)),
    Column("user_email", Text),
    Column("role", Text),
    Column("method", Text, nullable=False),
    Column("route", Text, nullable=False),
    Column("path_params", JSONB, nullable=False),
    Column("query_params", JSONB, nullable=False),
    Column("status_code", SmallInteger, nullable=False),
    Column("duration_ms", Float, nullable=False),
    Column("client_ip", INET),
    Column("user_agent", Text),
)
