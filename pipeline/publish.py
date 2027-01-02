"""Serve gold to the app: replace the rows of the `gold` schema in Neon Postgres with the latest build.

Everything happens in one transaction: readers see the previous build until the commit, and a failure on any table
leaves all of them, and publish_log, as they were. The tables themselves belong to the migrations (`migrations/`);
publish only replaces rows, so it runs as a role that cannot change tables.

Security:
- Connection string only from env (NEON_PIPELINE_DATABASE_URL, falling back to NEON_DATABASE_URL), never logged.
- TLS is enforced: sslmode is forced to 'require' unless already verify-ca/verify-full.
- Table names come from a fixed allowlist and column names from the database's own schema; data goes through COPY.
- Only the latest complete build is published, read at the snapshots its manifest lists; a held build is refused
  unless it was released by name (`python -m pipeline release`).
- Use a least-privilege writer role (see sql/neon_roles.sql); the app should connect with a read-only role.
"""
from __future__ import annotations

import json
import logging
import os
from tempfile import SpooledTemporaryFile
from urllib.parse import urlsplit

import pyarrow as pa
import pyarrow.compute as pc
import requests
from pyarrow import csv
from pyiceberg.catalog import Catalog
from sqlalchemy import Connection, create_engine, text
from sqlalchemy.engine import URL

from .build import Manifest, publishable_manifest
from .config import Settings
from .db import is_local, postgres_url
from .gold import GOLD_TABLES

log = logging.getLogger(__name__)
NEON_SCHEMA = "gold"
PUBLISH_LOCK = 7_230_001  # advisory lock id: any fixed number no other job in this database uses
# Parents first, because of the foreign keys. player and team are derived from the profile.
LOAD_ORDER = ["player", "team", *(m.removeprefix("gold_") for m in GOLD_TABLES)]


def neon_url() -> URL:
    return postgres_url("NEON_PIPELINE_DATABASE_URL", "NEON_DATABASE_URL")


def read_table(catalog: Catalog, manifest: Manifest, identifier: str) -> pa.Table:
    """A table exactly as this build wrote it, even if a later unfinished build has since overwritten it."""
    version = manifest.gold.get(identifier)
    if version is None:
        raise RuntimeError(f"Build {manifest.build_id} has no {identifier}; run `python -m pipeline gold` again")
    tbl = catalog.load_table(identifier).scan(snapshot_id=version.snapshot_id).to_arrow()
    if tbl.num_rows != version.rows:
        raise RuntimeError(f"{identifier}: read {tbl.num_rows} rows, but build {manifest.build_id} "
                           f"wrote {version.rows}")
    return tbl


def latest(profile: pa.Table, key: str, name: str) -> pa.Table:
    """One row per key, named as in its latest season."""
    df = profile.select([key, name, "season"]).to_pandas().sort_values("season")
    return pa.Table.from_pandas(df.drop_duplicates(key, keep="last")[[key, name]], preserve_index=False)


def read_build(catalog: Catalog, manifest: Manifest) -> dict[str, pa.Table]:
    tables = {n: read_table(catalog, manifest, f"gold.{n}") for n in (m.removeprefix("gold_") for m in GOLD_TABLES)}
    profile = tables["player_season_profile"]
    return {"player": latest(profile, "player_id", "player_name"),
            "team": latest(profile, "team_id", "team_abbreviation"), **tables}


def table_columns(conn: Connection) -> dict[str, list[str]]:
    rows = conn.execute(text("""
        select table_name, column_name from information_schema.columns
        where table_schema = :schema order by table_name, ordinal_position
    """), {"schema": NEON_SCHEMA})
    columns: dict[str, list[str]] = {}
    for table, column in rows:
        columns.setdefault(table, []).append(column)
    if missing := {*LOAD_ORDER, "publish_log"} - columns.keys():
        raise RuntimeError(f"The database has no {', '.join(sorted(missing))} in schema {NEON_SCHEMA}; "
                           "run `alembic upgrade head` first")
    return columns


def nan_to_null(column: pa.ChunkedArray) -> pa.ChunkedArray:
    """In the lake NaN means "no value", but Postgres would store it as a number that sorts above all others."""
    if not pa.types.is_floating(column.type):
        return column
    return pc.if_else(pc.is_nan(column), pa.scalar(None, column.type), column)


def copy_rows(conn: Connection, name: str, data: pa.Table, columns: list[str]) -> None:
    """Load exactly the columns the database has. A column it lacks is left out; one the build lacks is an error."""
    if missing := set(columns) - set(data.column_names):
        raise RuntimeError(f"{name}: the build has no {', '.join(sorted(missing))}; "
                           "run `python -m pipeline gold` again")
    if extra := set(data.column_names) - set(columns):
        log.info("%s: not in the database, left out: %s", name, ", ".join(sorted(extra)))
    data = pa.table({c: nan_to_null(data[c]) for c in columns})
    quoted = ", ".join(f'"{c}"' for c in columns)
    with SpooledTemporaryFile(max_size=32 * 2**20) as buffer:
        # Arrow quotes every string and leaves nulls empty, which is how COPY tells '' from null
        csv.write_csv(data, buffer, csv.WriteOptions(include_header=False))
        buffer.seek(0)
        with conn.connection.cursor() as cur:
            cur.copy_expert(f'copy "{NEON_SCHEMA}"."{name}" ({quoted}) from stdin with (format csv)', buffer)
            loaded = cur.rowcount
    if loaded != data.num_rows:
        raise RuntimeError(f"{name}: loaded {loaded} rows, expected {data.num_rows}")


def record(conn: Connection, manifest: Manifest, counts: dict[str, int]) -> None:
    conn.execute(text(f"""
        insert into "{NEON_SCHEMA}".publish_log
            (build_id, row_counts, gold_snapshots, silver_snapshots, mlflow_run_id)
        values (:build_id, cast(:rows as jsonb), cast(:gold as jsonb), cast(:silver as jsonb), :run_id)
    """), {"build_id": manifest.build_id, "rows": json.dumps(counts),
           "gold": json.dumps({k: v.snapshot_id for k, v in manifest.gold.items()}),
           "silver": json.dumps(manifest.silver), "run_id": manifest.mlflow_run_id})


def refresh_web() -> None:
    """Tell the web app to drop its cached pages. The data is already live, so a problem here is only a warning."""
    base, secret = os.getenv("NBA_WEB_URL"), os.getenv("NBA_REVALIDATE_SECRET")
    if not base or not secret:
        log.warning("web cache not cleared (NBA_WEB_URL or NBA_REVALIDATE_SECRET is not set): "
                    "pages can show the previous build for hours")
        return
    try:
        url = urlsplit(base)
        # Plain http would expose the secret, except on this machine or between containers
        if url.scheme != "https" and not is_local(url.hostname):
            raise ValueError("NBA_WEB_URL must be https")
        response = requests.post(f"{base.rstrip('/')}/api/revalidate", timeout=15, allow_redirects=False,
                                 headers={"Authorization": f"Bearer {secret}"})
        if response.status_code != 200:
            raise RuntimeError(f"HTTP {response.status_code}")
        log.info("web cache cleared")
    except (requests.RequestException, RuntimeError, ValueError) as e:
        log.warning("the build is live, but the web cache was not cleared, so pages can show the previous build "
                    "for hours: %s", e)


def publish(settings: Settings, catalog: Catalog) -> dict[str, int]:
    manifest = publishable_manifest(settings)  # before connecting: a held build never reaches the database
    if manifest.held_reason:
        log.warning("build %s broke a quality limit and was released (%s): %s", manifest.build_id,
                    manifest.released_reason, manifest.held_reason)
    url = neon_url()
    tables = read_build(catalog, manifest)  # also before: no transaction stays open while files are read
    log.info("publishing build %s to %s", manifest.build_id, url.render_as_string(hide_password=True).split("@")[-1])
    counts = {}
    engine = create_engine(url)
    try:
        with engine.begin() as conn:
            columns = table_columns(conn)
            conn.execute(text("select pg_advisory_xact_lock(:id)"), {"id": PUBLISH_LOCK})  # one publish at a time
            for name in reversed(LOAD_ORDER):
                conn.execute(text(f'delete from "{NEON_SCHEMA}"."{name}"'))
            for name in LOAD_ORDER:
                copy_rows(conn, name, tables[name], columns[name])
                counts[f"{NEON_SCHEMA}.{name}"] = tables[name].num_rows
                log.info("%s.%s: %d rows", NEON_SCHEMA, name, tables[name].num_rows)
            record(conn, manifest, counts)
        log.info("build %s is live", manifest.build_id)
    finally:
        engine.dispose()
    refresh_web()
    return counts
