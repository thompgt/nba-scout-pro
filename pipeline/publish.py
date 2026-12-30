"""Serve gold to the app: copy gold Iceberg tables into a dedicated `gold` schema in Neon Postgres.

Security:
- Connection string only from env (NEON_PIPELINE_DATABASE_URL, falling back to NEON_DATABASE_URL), never logged.
- TLS is enforced: sslmode is forced to 'require' unless already verify-ca/verify-full.
- Table names come from a fixed allowlist; data goes through parameterized inserts.
- Only the latest complete build is published, read at the snapshots its manifest lists; a held build is refused.
- Each table is loaded into a staging table and swapped in one transaction, so readers never see partial data.
- Use a least-privilege writer role (see sql/neon_roles.sql); the app should connect with a read-only role.
"""
from __future__ import annotations

import logging

import pandas as pd
from pyiceberg.catalog import Catalog
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

from .build import Manifest, publishable_manifest
from .config import Settings
from .db import postgres_url
from .gold import GOLD_TABLES

log = logging.getLogger(__name__)
NEON_SCHEMA = "gold"


def neon_url() -> URL:
    return postgres_url("NEON_PIPELINE_DATABASE_URL", "NEON_DATABASE_URL")


def read_table(catalog: Catalog, manifest: Manifest, identifier: str) -> pd.DataFrame:
    """A table exactly as this build wrote it, even if a later unfinished build has since overwritten it."""
    version = manifest.gold.get(identifier)
    if version is None:
        raise RuntimeError(f"Build {manifest.build_id} has no {identifier}; run `python -m pipeline gold` again")
    df = catalog.load_table(identifier).scan(snapshot_id=version.snapshot_id).to_pandas()
    if len(df) != version.rows:
        raise RuntimeError(f"{identifier}: read {len(df)} rows, but build {manifest.build_id} wrote {version.rows}")
    return df


def publish(settings: Settings, catalog: Catalog) -> dict[str, int]:
    manifest = publishable_manifest(settings)  # before connecting: a held build never reaches the database
    url = neon_url()
    log.info("publishing build %s to %s", manifest.build_id, url.render_as_string(hide_password=True).split("@")[-1])
    engine = create_engine(url, pool_pre_ping=True)
    counts = {}
    try:
        with engine.begin() as conn:
            conn.execute(text(f'create schema if not exists "{NEON_SCHEMA}"'))
        for model, key in GOLD_TABLES.items():
            name = model.removeprefix("gold_")
            df = read_table(catalog, manifest, f"gold.{name}")
            staging = f"{name}__staging"
            with engine.begin() as conn:  # one transaction: load, validate, swap
                df.to_sql(staging, conn, schema=NEON_SCHEMA, if_exists="replace", index=False,
                          method="multi", chunksize=1000)
                loaded = conn.execute(text(f'select count(*) from "{NEON_SCHEMA}"."{staging}"')).scalar_one()
                if loaded != len(df):
                    raise RuntimeError(f"{name}: loaded {loaded} rows, expected {len(df)}")
                conn.execute(text(f'alter table "{NEON_SCHEMA}"."{staging}" add primary key ("{key}")'))
                conn.execute(text(f'drop table if exists "{NEON_SCHEMA}"."{name}"'))
                conn.execute(text(f'alter table "{NEON_SCHEMA}"."{staging}" rename to "{name}"'))
                conn.execute(text(f'alter index "{NEON_SCHEMA}"."{staging}_pkey" rename to "{name}_pkey"'))
            counts[f"{NEON_SCHEMA}.{name}"] = len(df)
            log.info("neon %s.%s: %d rows", NEON_SCHEMA, name, len(df))
    finally:
        engine.dispose()
    return counts
