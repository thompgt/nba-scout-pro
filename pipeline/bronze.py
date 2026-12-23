"""Bronze layer: raw nba_api responses landed unchanged as immutable, append-only Parquet files.

Layout: lake/bronze/<endpoint>/season=<YYYY-YY>/ingested_at=<UTC ts>.parquet
"""
from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from .config import Settings, safe_child, validate_season

log = logging.getLogger(__name__)

API_TIMEOUT_S = 60
MAX_ATTEMPTS = 4
POLITE_DELAY_S = 1.5  # stats.nba.com throttles aggressive clients


def _fetch_base(season: str) -> pd.DataFrame:
    from nba_api.stats.endpoints import leaguedashplayerstats

    return leaguedashplayerstats.LeagueDashPlayerStats(
        season=season, per_mode_detailed="Totals", measure_type_detailed_defense="Base", timeout=API_TIMEOUT_S
    ).get_data_frames()[0]


def _fetch_advanced(season: str) -> pd.DataFrame:
    from nba_api.stats.endpoints import leaguedashplayerstats

    return leaguedashplayerstats.LeagueDashPlayerStats(
        season=season, per_mode_detailed="Totals", measure_type_detailed_defense="Advanced", timeout=API_TIMEOUT_S
    ).get_data_frames()[0]


def _fetch_game_logs(season: str) -> pd.DataFrame:
    from nba_api.stats.endpoints import playergamelogs

    return playergamelogs.PlayerGameLogs(season_nullable=season, timeout=API_TIMEOUT_S).get_data_frames()[0]


ENDPOINTS: dict[str, Callable[[str], pd.DataFrame]] = {
    "player_season_base": _fetch_base,
    "player_season_advanced": _fetch_advanced,
    "player_game_logs": _fetch_game_logs,
}


def _with_retries(fn: Callable[[], pd.DataFrame], name: str) -> pd.DataFrame:
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            return fn()
        except Exception as exc:  # nba_api raises a mix of requests/JSON errors
            if attempt == MAX_ATTEMPTS:
                raise RuntimeError(f"{name}: failed after {MAX_ATTEMPTS} attempts") from exc
            wait = 2**attempt
            log.warning("%s: attempt %d failed (%s); retrying in %ss", name, attempt, type(exc).__name__, wait)
            time.sleep(wait)
    raise AssertionError("unreachable")


def write_bronze(settings: Settings, endpoint: str, season: str, df: pd.DataFrame) -> Path:
    if endpoint not in ENDPOINTS:
        raise ValueError(f"Unknown endpoint {endpoint!r}")
    validate_season(season)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    out_dir = safe_child(settings.bronze_root, endpoint, f"season={season}")
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"ingested_at={ts}.parquet"
    table = pa.Table.from_pandas(df, preserve_index=False)
    table = table.replace_schema_metadata(
        {**(table.schema.metadata or {}), b"source": f"nba_api:{endpoint}".encode(), b"ingested_at": ts.encode()}
    )
    tmp = out.with_suffix(".tmp")
    pq.write_table(table, tmp, compression="zstd")
    tmp.replace(out)  # atomic: readers never see a half-written file
    log.info("bronze %s %s: %d rows -> %s", endpoint, season, len(df), out.name)
    return out


def ingest_season(settings: Settings, season: str) -> dict[str, Path]:
    validate_season(season)
    written = {}
    for name, fetch in ENDPOINTS.items():
        df = _with_retries(lambda: fetch(season), f"{name}[{season}]")
        if df.empty:
            raise RuntimeError(f"{name}[{season}] returned no rows")
        written[name] = write_bronze(settings, name, season, df)
        time.sleep(POLITE_DELAY_S)
    return written


def latest_bronze(settings: Settings, endpoint: str, season: str) -> Path:
    folder = safe_child(settings.bronze_root, endpoint, f"season={validate_season(season)}")
    files = sorted(folder.glob("ingested_at=*.parquet"))
    if not files:
        raise FileNotFoundError(f"No bronze data for {endpoint} {season}; run ingest first")
    return files[-1]  # timestamps sort lexically
