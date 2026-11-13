"""Alembic environment. Migrations only run through coreops_api.migrate.upgrade(), which passes
an open connection (as coreops_migrator) and the API role name in config.attributes."""

from alembic import context

connection = context.config.attributes["connection"]
context.configure(connection=connection, target_metadata=None, version_table_schema="app")

with context.begin_transaction():
    context.run_migrations()
