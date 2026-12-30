"""Alembic environment. Migrations are plain SQL, so there is no model metadata and no autogenerate.

NBA_MIGRATION_DATABASE_URL must be set on purpose: there is no fallback to the app's or the pipeline's URL, so a
migration never reaches Neon by accident. It needs the owner role; the pipeline and app roles cannot change tables.
"""
from alembic import context
from sqlalchemy import create_engine, pool

from pipeline.db import postgres_url

if context.is_offline_mode():
    raise SystemExit("Offline mode is not supported: migrations convert existing data")

engine = create_engine(postgres_url("NBA_MIGRATION_DATABASE_URL"), poolclass=pool.NullPool)
with engine.connect() as connection:
    context.configure(connection=connection)
    with context.begin_transaction():  # Postgres DDL is transactional: all pending migrations apply, or none
        context.run_migrations()
engine.dispose()
