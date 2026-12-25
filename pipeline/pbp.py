"""Play-by-play bronze: one immutable Parquet file per game, so ingestion is resumable and incremental.

Layout: lake/bronze/play_by_play/season=<YYYY-YY>/game_id=<id>.parquet

There is no league-wide play-by-play endpoint, so this makes one PlayByPlayV3 call per game (about 3 s plus
a polite delay). A full season is roughly 1,300 games (~1.5 h). Games already on disk are skipped, so an
interrupted run picks up where it stopped. Only regular-season, play-in and playoff games are fetched, and a game
is stored only once it is finished: files are never refetched, so a partial game would stay partial.
"""
from __future__ import annotations

import logging
import re
import time

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from .bronze import API_TIMEOUT_S, POLITE_DELAY_S, _with_retries, latest_bronze
from .config import Settings, safe_child, validate_season

log = logging.getLogger(__name__)
ENDPOINT = "play_by_play"
KEEP = ["gameId", "actionNumber", "clock", "period", "teamId", "teamTricode", "personId", "playerName",
        "playerNameI", "scoreHome", "scoreAway", "location", "description", "actionType", "subType",
        "isFieldGoal", "shotResult", "shotValue"]
GAME_ID = re.compile(r"^00[245]\d{7}$")


def game_dir(settings: Settings, season: str):
    return safe_child(settings.bronze_root, ENDPOINT, f"season={validate_season(season)}")


def fetch_game(game_id: str) -> pd.DataFrame:
    from nba_api.stats.endpoints import playbyplayv3

    if not GAME_ID.fullmatch(game_id):
        raise ValueError(f"unexpected game id {game_id!r}")
    df = playbyplayv3.PlayByPlayV3(game_id=game_id, timeout=API_TIMEOUT_S).get_data_frames()[0]
    return df[[c for c in KEEP if c in df.columns]]


def is_finished(df: pd.DataFrame) -> bool:
    """The last period (4th or overtime) has ended and the score is not tied."""
    if df.empty or df.period.max() < 4:
        return False
    end = df[(df.period == df.period.max()) & (df.actionType == "period") & (df.subType == "end")]
    return not end.empty and end.scoreHome.iloc[-1] != end.scoreAway.iloc[-1]


def season_game_ids(settings: Settings, season: str) -> list[str]:
    """Games already in the season's latest bronze game logs, so no extra API call is needed."""
    logs = pq.read_table(latest_bronze(settings, "player_game_logs", season), columns=["GAME_ID"])
    return sorted({str(g).zfill(10) for g in logs["GAME_ID"].unique().to_pylist()})


def ingest_pbp(settings: Settings, season: str, game_ids: list[str], limit: int | None = None) -> int:
    folder = game_dir(settings, season)
    folder.mkdir(parents=True, exist_ok=True)
    todo = [g for g in sorted(set(game_ids)) if GAME_ID.fullmatch(g) and not (folder / f"game_id={g}.parquet").exists()]
    if limit is not None:
        todo = todo[:limit]
    log.info("play-by-play %s: %d games to fetch", season, len(todo))
    done = 0
    for i, gid in enumerate(todo, 1):
        try:
            df = _with_retries(lambda gid=gid: fetch_game(gid), f"pbp[{gid}]")
        except RuntimeError as exc:  # keep going: one bad game should not stop a 1.5 h run
            log.warning("%s", exc)
            continue
        finally:
            time.sleep(POLITE_DELAY_S)
        if not is_finished(df):
            log.warning("pbp[%s]: game is not finished; skipping it for now", gid)
            continue
        out = folder / f"game_id={gid}.parquet"
        tmp = out.with_suffix(".tmp")
        pq.write_table(pa.Table.from_pandas(df.astype({"clock": "string"}), preserve_index=False), tmp, compression="zstd")
        tmp.replace(out)
        done += 1
        if i % 50 == 0:
            log.info("play-by-play %s: %d/%d", season, i, len(todo))
    log.info("play-by-play %s: stored %d of %d games", season, done, len(todo))
    return done


def load_pbp(settings: Settings, season: str) -> pd.DataFrame:
    files = sorted(game_dir(settings, season).glob("game_id=*.parquet"))
    if not files:
        return pd.DataFrame(columns=KEEP)
    return pd.concat((pq.read_table(f).to_pandas() for f in files), ignore_index=True)
