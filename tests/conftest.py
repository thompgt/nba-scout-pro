import numpy as np
import pandas as pd
import pytest

from pipeline.config import Settings

COUNTING = ["FGM", "FGA", "FG3M", "FG3A", "FTM", "FTA", "OREB", "DREB", "REB", "AST", "TOV", "STL", "BLK", "PF", "PTS"]


def _counting(rng, n, scale):
    fga = rng.integers(5, 20, n) * scale
    fg3a = fga // 3
    fta = rng.integers(0, 8, n) * scale
    oreb, dreb = rng.integers(0, 4, n) * scale, rng.integers(1, 8, n) * scale
    d = dict(FGA=fga, FGM=fga // 2, FG3A=fg3a, FG3M=fg3a // 3, FTA=fta, FTM=fta * 3 // 4,
             OREB=oreb, DREB=dreb, REB=oreb + dreb, AST=rng.integers(0, 8, n) * scale,
             TOV=rng.integers(0, 4, n) * scale, STL=rng.integers(0, 3, n) * scale,
             BLK=rng.integers(0, 3, n) * scale, PF=rng.integers(0, 5, n) * scale)
    d["PTS"] = 2 * (d["FGM"] - d["FG3M"]) + 3 * d["FG3M"] + d["FTM"]
    return d


@pytest.fixture
def raw_frames():
    """Synthetic bronze frames shaped like nba_api output (no network)."""
    rng = np.random.default_rng(0)
    n, games = 30, 12
    ids = np.arange(1, n + 1) * 1000
    common = dict(PLAYER_ID=ids, PLAYER_NAME=[f"Player {i}" for i in ids], TEAM_ID=1610612737,
                  TEAM_ABBREVIATION="ATL", NICKNAME="x")
    base = pd.DataFrame({**common, "AGE": 25.0, "GP": games, "MIN": rng.uniform(150, 400, n),
                         **_counting(rng, n, games), "FG_PCT": 0.5, "FG3_PCT": 0.33, "FT_PCT": 0.75,
                         "PLUS_MINUS": rng.normal(0, 50, n), "EXTRA_RANK": 1})
    adv = pd.DataFrame({**common, "POSS": rng.integers(300, 900, n), "PACE": 99.0, "OFF_RATING": 112.0,
                        "DEF_RATING": 110.0, "NET_RATING": 2.0, "TS_PCT": rng.uniform(0.45, 0.65, n),
                        "EFG_PCT": 0.52, "USG_PCT": rng.uniform(0.1, 0.35, n), "AST_PCT": 0.15,
                        "OREB_PCT": 0.05, "DREB_PCT": 0.15, "REB_PCT": 0.1, "PIE": 0.1})
    rows = []
    for g in range(games):
        c = _counting(rng, n, 1)
        rows.append(pd.DataFrame({**common, "SEASON_YEAR": "2023-24", "GAME_ID": f"00223{g:05d}",
                                  "GAME_DATE": f"2023-11-{g + 1:02d}T00:00:00", "MATCHUP": "ATL vs. BOS",
                                  "WL": "W", "MIN": 30.0, **c, "PLUS_MINUS": 1.0}))
    return {"player_season_base": base, "player_season_advanced": adv, "player_game_logs": pd.concat(rows)}


@pytest.fixture
def settings(tmp_path):
    return Settings(lake_root=tmp_path)
