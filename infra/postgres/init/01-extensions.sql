-- Runs once, when the Postgres data volume is first created.
-- Later phases add tables; Phase 0 only prepares extensions and base schemas.

CREATE EXTENSION IF NOT EXISTS vector;

-- Raw Olist tables land here (Phase 1).
CREATE SCHEMA IF NOT EXISTS raw;
-- Application tables: users, audit log, LLM cost tracking (Phase 2+).
CREATE SCHEMA IF NOT EXISTS app;
