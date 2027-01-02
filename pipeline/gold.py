"""Gold layer: stage silver Iceberg tables into DuckDB, run dbt (models + tests),
then write each gold model back out as an Iceberg table in the `gold` namespace."""
from __future__ import annotations

import logging
import os
from datetime import UTC, datetime

import duckdb
from pyiceberg.catalog import Catalog

from . import quality, tracking
from .archetypes import build_archetypes
from .build import Manifest, TableVersion, last_good_manifest, new_build_id, save_manifest
from .catalog import snapshot_id, snapshot_ids, write_table
from .config import REPO_ROOT, Settings
from .impact import build_impact
from .schemas import CONTRACTS
from .soft_archetypes import build_soft_archetypes

log = logging.getLogger(__name__)

DBT_PROJECT = REPO_ROOT / "dbt" / "nba_gold"
# Allowlist: only these dbt models are exported, so table names never come from user input.
GOLD_TABLES = {
    "gold_player_season_profile": "player_season_key",
    "gold_player_season_percentiles": "player_season_key",
    "gold_player_game_form": "player_game_key",
    "gold_player_shot_bins": "player_season_bin_key",
    "gold_player_shot_zones": "player_season_zone_key",
    "gold_player_archetypes": "player_season_key",  # built in Python (pipeline/archetypes.py), not dbt
    "gold_player_archetype_mix": "player_archetype_key",  # PyTorch soft archetypes (pipeline/soft_archetypes.py)
    "gold_player_true_impact": "player_season_key",  # built in Python (pipeline/impact.py): PSM + double ML
}


def stage_silver(settings: Settings, catalog: Catalog) -> None:
    con = duckdb.connect(str(settings.duckdb_path))
    try:
        con.execute("create schema if not exists silver")
        for contract in CONTRACTS.values():
            if catalog.table_exists(contract.identifier):
                arrow_tbl = catalog.load_table(contract.identifier).scan().to_arrow()
            else:
                log.warning("%s not built yet; staging it empty", contract.identifier)
                arrow_tbl = contract.arrow_schema().empty_table()
            name = contract.identifier.split(".", 1)[1]
            con.register("_staging", arrow_tbl)
            con.execute(f'create or replace table silver."{name}" as select * from _staging')
            con.unregister("_staging")
            log.info("staged silver.%s (%d rows) into DuckDB", name, arrow_tbl.num_rows)
    finally:
        con.close()


def run_dbt(settings: Settings) -> None:
    from dbt.cli.main import dbtRunner

    os.environ["NBA_DUCKDB_PATH"] = settings.duckdb_path.as_posix()
    args = ["build", "--project-dir", str(DBT_PROJECT), "--profiles-dir", str(DBT_PROJECT)]
    result = dbtRunner().invoke(args)
    if not result.success:
        raise RuntimeError("dbt build failed (a model or a data test failed); gold was not exported")


def export_gold(settings: Settings, catalog: Catalog) -> tuple[dict[str, TableVersion], quality.Measures]:
    """Run the models and save every gold table. Also returns what the quality limits are checked against."""
    con = duckdb.connect(str(settings.duckdb_path))
    versions = {}
    try:
        measures = quality.measure(con)
        for failure in quality.failures(measures):  # first, so bad input is named even if it makes a model fail
            log.error("quality limit broken: %s", failure)
        log.info("archetypes: %d player-seasons clustered", build_archetypes(con))
        log.info("soft archetypes: %d player-seasons mixed", build_soft_archetypes(con))
        log.info("true impact: %d player-seasons with a causal estimate", build_impact(con))
        for model in GOLD_TABLES:
            tbl = con.sql(f'select * from gold."{model}"').to_arrow_table()
            ident = f"gold.{model.removeprefix('gold_')}"
            written = write_table(catalog, ident, tbl)  # full refresh = one atomic Iceberg snapshot
            versions[ident] = TableVersion(snapshot_id(written), tbl.num_rows)
            log.info("gold iceberg %s: %d rows", ident, tbl.num_rows)
        measures = quality.measure_impact(con, measures)
    finally:
        con.close()
    return versions, measures


def build_gold(settings: Settings, catalog: Catalog) -> Manifest:
    now = datetime.now(UTC)
    build_id = new_build_id(now)
    log.info("build %s: started", build_id)
    stage_silver(settings, catalog)
    run_dbt(settings)
    silver = snapshot_ids(catalog, [c.identifier for c in CONTRACTS.values()])
    with tracking.pipeline_run(settings, {"build_id": build_id, **tracking.snapshot_tags(silver)}) as run_id:
        versions, measures = export_gold(settings, catalog)
        tracking.log_metrics({f"rows.{k}": v.rows for k, v in versions.items()})
    previous = last_good_manifest(settings)
    held_reason = "; ".join(quality.failures(measures, previous.quality if previous else None)) or None
    manifest = Manifest(build_id=build_id, created_at=now.isoformat(), gold=versions, silver=silver,
                        mlflow_run_id=run_id, held_reason=held_reason, quality=measures)
    save_manifest(settings, manifest)  # last: only a complete build can be published
    if held_reason:
        log.error("build %s is HELD and will not be published: %s", build_id, held_reason)
    return manifest
