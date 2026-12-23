"""Silver layer: typed, renamed, deduplicated and Pandera-validated Iceberg tables,
partitioned by season. Re-running a season atomically replaces just that season's partition."""
from __future__ import annotations

import logging

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from pyiceberg.catalog import Catalog
from pyiceberg.expressions import EqualTo

from .bronze import latest_bronze
from .catalog import write_table
from .config import Settings, validate_season
from .schemas import CONTRACTS, TableContract

log = logging.getLogger(__name__)


def clean(contract: TableContract, raw: pd.DataFrame, season: str, ingested_at: str) -> pd.DataFrame:
    mapping = {c.raw: c.name for c in contract.columns if c.raw}
    missing = set(mapping) - set(raw.columns)
    if missing:
        raise ValueError(f"{contract.endpoint}: bronze is missing columns {sorted(missing)}")
    df = raw[list(mapping)].rename(columns=mapping).copy()
    df["season"] = season
    df["_ingested_at"] = ingested_at
    if "game_date" in df:
        df["game_date"] = pd.to_datetime(df["game_date"]).dt.normalize()
    if "game_id" in df:
        df["game_id"] = df["game_id"].astype(str).str.zfill(10)
    # nba_api can repeat a row (e.g. same player listed twice); keep the last occurrence
    df = df.drop_duplicates(subset=contract.unique_key, keep="last")
    return df[[c.name for c in contract.columns]]


def validate(contract: TableContract, df: pd.DataFrame) -> pd.DataFrame:
    # lazy=True collects every failing check instead of stopping at the first
    return contract.pandera_schema().validate(df, lazy=True)


def to_arrow(contract: TableContract, df: pd.DataFrame) -> pa.Table:
    out = df.copy()
    if "game_date" in out:
        out["game_date"] = out["game_date"].dt.date
    return pa.Table.from_pandas(out, schema=contract.arrow_schema(), preserve_index=False)


def build_silver(settings: Settings, catalog: Catalog, season: str) -> dict[str, int]:
    validate_season(season)
    counts = {}
    for endpoint, contract in CONTRACTS.items():
        path = latest_bronze(settings, endpoint, season)
        ingested_at = path.stem.split("=", 1)[1]
        raw = pq.read_table(path).to_pandas()
        df = validate(contract, clean(contract, raw, season, ingested_at))
        write_table(catalog, contract.identifier, to_arrow(contract, df),
                    partition_by="season", overwrite_filter=EqualTo("season", season))
        counts[contract.identifier] = len(df)
        log.info("silver %s %s: %d rows", contract.identifier, season, len(df))
    return counts
