"""Read-only access to the Neon `gold` schema published by the pipeline (see pipeline/publish.py).

Connect with a read-only role (nba_app in sql/neon_roles.sql) via NEON_DATABASE_URL.
"""
import os

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

load_dotenv()

SAFE_SSL = {"require", "verify-ca", "verify-full"}

# Gold column -> name the app's charts and ML engine expect
PROFILE_COLUMNS = {
    "player_id": "player_id", "player_name": "player_name", "team_abbreviation": "team_abbreviation",
    "season": "season", "age": "age", "gp": "gp", "mpg": "min",
    "pts_pg": "pts", "reb_pg": "reb", "ast_pg": "ast", "stl_pg": "stl", "blk_pg": "blk",
    "pts_per100": "pts_per100", "stl_per100": "stl_per100", "blk_per100": "blk_per100",
    "ts_pct": "ts_pct", "ast_pct": "ast_pct", "usg_pct": "usg_pct",
    "oreb_pct": "oreb_pct", "dreb_pct": "dreb_pct", "three_pt_rate": "three_pt_rate",
    "net_rating": "net_rating", "image_url": "image_url",
}
PERCENTILE_LABELS = {
    "pts_per100_pctl": "Scoring Volume", "ts_pct_pctl": "TS%", "ast_pct_pctl": "AST%", "usg_pct_pctl": "USG%",
    "oreb_pct_pctl": "OREB%", "dreb_pct_pctl": "DREB%", "stl_per100_pctl": "STL/100", "blk_per100_pctl": "BLK/100",
}


def _engine():
    raw = os.getenv("NEON_DATABASE_URL")
    if not raw:
        raise RuntimeError("NEON_DATABASE_URL is not set")
    url = make_url(raw)
    if url.query.get("sslmode") not in SAFE_SSL:
        url = url.update_query_dict({"sslmode": "require"})
    if url.drivername == "postgresql":
        url = url.set(drivername="postgresql+psycopg2")
    return create_engine(url, pool_pre_ping=True, pool_recycle=300)


ENGINE = _engine()


def list_seasons() -> list[str]:
    """Seasons available in gold, newest first."""
    with ENGINE.connect() as conn:
        rows = conn.execute(text("select distinct season from gold.player_season_profile order by season desc"))
        return [r[0] for r in rows]


def load_season(season: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Qualified players' profiles and their within-season percentiles for one season."""
    cols = ", ".join(f'"{c}"' for c in PROFILE_COLUMNS)
    pcts = ", ".join(f'"{c}"' for c in PERCENTILE_LABELS)
    with ENGINE.connect() as conn:
        stats = pd.read_sql(
            text(f"select {cols} from gold.player_season_profile where season = :season and is_qualified "
                 "order by player_name"),
            conn, params={"season": season})
        pct = pd.read_sql(
            text(f"select player_id, player_name, {pcts} from gold.player_season_percentiles where season = :season"),
            conn, params={"season": season})
    stats = stats.rename(columns=PROFILE_COLUMNS).dropna(subset=list(CLUSTER_FEATURES)).reset_index(drop=True)
    pct = pct.rename(columns=PERCENTILE_LABELS)
    pct = pct[pct["player_id"].isin(stats["player_id"])].reset_index(drop=True)
    return stats, pct


# Same order the archetype heuristics in ml_engine expect: pts, ts, ast, usg, oreb, dreb, stl, blk, then three-point rate
CLUSTER_FEATURES = ("pts_per100", "ts_pct", "ast_pct", "usg_pct", "oreb_pct", "dreb_pct", "stl_per100", "blk_per100",
                    "three_pt_rate")
