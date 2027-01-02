import os
import secrets

import numpy as np
import pandas as pd
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

from pipeline.config import REPO_ROOT, Settings
from pipeline.db import LOCAL_HOSTS, postgres_url

COUNTING = ["FGM", "FGA", "FG3M", "FG3A", "FTM", "FTA", "OREB", "DREB", "REB", "AST", "TOV", "STL", "BLK", "PF", "PTS"]


def _counting(rng, n):
    fga, fta = rng.integers(2, 10, n), rng.integers(0, 4, n)
    fg3a, oreb, dreb = fga // 3, rng.integers(0, 3, n), rng.integers(1, 5, n)
    d = dict(FGA=fga, FGM=fga // 2, FG3A=fg3a, FG3M=fg3a // 3, FTA=fta, FTM=fta * 3 // 4,
             OREB=oreb, DREB=dreb, REB=oreb + dreb, AST=rng.integers(0, 5, n), TOV=rng.integers(0, 3, n),
             STL=rng.integers(0, 2, n), BLK=rng.integers(0, 2, n), PF=rng.integers(0, 4, n))
    d["PTS"] = 2 * (d["FGM"] - d["FG3M"]) + 3 * d["FG3M"] + d["FTM"]
    return d


def make_raw_frames():
    """Synthetic bronze frames shaped like nba_api output (no network): two teams that play each other 12 times.
    Season totals and shots add up to the game logs, so a build from them passes every quality limit."""
    rng = np.random.default_rng(0)
    n, games = 30, 12
    ids = np.arange(1, n + 1) * 1000
    atlanta = np.arange(n) % 2 == 0
    common = dict(PLAYER_ID=ids, PLAYER_NAME=[f"Player {i}" for i in ids],
                  TEAM_ID=np.where(atlanta, 1610612737, 1610612738),
                  TEAM_ABBREVIATION=np.where(atlanta, "ATL", "BOS"), NICKNAME="x")
    adv = pd.DataFrame({**common, "POSS": rng.integers(300, 900, n), "PACE": 99.0, "OFF_RATING": 112.0,
                        "DEF_RATING": 110.0, "NET_RATING": 2.0, "TS_PCT": rng.uniform(0.45, 0.65, n),
                        "EFG_PCT": 0.52, "USG_PCT": rng.uniform(0.1, 0.35, n), "AST_PCT": 0.15,
                        "OREB_PCT": 0.05, "DREB_PCT": 0.15, "REB_PCT": 0.1, "PIE": 0.1})
    logs = pd.concat([
        pd.DataFrame({**common, "SEASON_YEAR": "2023-24", "GAME_ID": f"00223{g:05d}",
                      "GAME_DATE": f"2023-11-{g + 1:02d}T00:00:00",
                      "MATCHUP": np.where(atlanta, "ATL vs. BOS", "BOS @ ATL"), "WL": np.where(atlanta, "W", "L"),
                      "MIN": 16.0, **_counting(rng, n), "PLUS_MINUS": 1.0})
        for g in range(games)], ignore_index=True)
    totals = logs.groupby("PLAYER_ID")[["MIN", *COUNTING, "PLUS_MINUS"]].sum().reindex(ids).reset_index(drop=True)
    base = pd.concat([pd.DataFrame({**common, "AGE": 25.0, "GP": games, "FG_PCT": 0.5, "FG3_PCT": 0.33,
                                    "FT_PCT": 0.75, "EXTRA_RANK": 1}), totals], axis=1)
    shots = logs.loc[logs.index.repeat(logs.FGA), ["GAME_ID", "PLAYER_ID", "TEAM_ID"]].reset_index(drop=True)
    m = len(shots)
    shots = shots.assign(
        GRID_TYPE="Shot Chart Detail", GAME_EVENT_ID=np.arange(m), GAME_DATE="20231101", PERIOD=rng.integers(1, 5, m),
        SHOT_TYPE=rng.choice(["2PT Field Goal", "3PT Field Goal"], m),
        SHOT_ZONE_BASIC=rng.choice(["Restricted Area", "Mid-Range", "Above the Break 3"], m),
        SHOT_DISTANCE=rng.integers(0, 30, m), LOC_X=rng.integers(-250, 250, m),
        LOC_Y=rng.integers(-40, 440, m), SHOT_MADE_FLAG=rng.integers(0, 2, m))
    return {"player_season_base": base, "player_season_advanced": adv, "player_game_logs": logs, "shots": shots}


@pytest.fixture
def raw_frames():
    return make_raw_frames()


@pytest.fixture
def settings(tmp_path):
    return Settings(lake_root=tmp_path)


@pytest.fixture
def server():
    """A local Postgres. Tests that use it are skipped unless TEST_POSTGRES_URL points at one, for example:

        docker run -d --name nba-test-pg -e POSTGRES_PASSWORD=local -p 127.0.0.1:55440:5432 postgres:17-alpine
        TEST_POSTGRES_URL="postgresql://postgres:local@127.0.0.1:55440/postgres?sslmode=disable"
    """
    if not os.getenv("TEST_POSTGRES_URL"):
        pytest.skip("needs TEST_POSTGRES_URL (local Postgres)")
    url = postgres_url("TEST_POSTGRES_URL")
    assert url.host in LOCAL_HOSTS, "tests only run against a local Postgres"
    engine = create_engine(url, isolation_level="AUTOCOMMIT")
    with engine.connect() as conn:
        yield conn, url
    engine.dispose()


@pytest.fixture
def db(server, monkeypatch):
    """An empty database for one test, dropped afterwards."""
    conn, url = server
    name = f"nba_test_{secrets.token_hex(4)}"
    conn.execute(text(f"create database {name}"))
    url = url.set(database=name)
    monkeypatch.setenv("NBA_MIGRATION_DATABASE_URL", url.render_as_string(hide_password=False))
    engine = create_engine(url)
    yield engine
    engine.dispose()
    conn.execute(text(f"drop database {name} with (force)"))


def migrate(revision="head"):
    command.upgrade(Config(REPO_ROOT / "alembic.ini"), revision)


def run(engine, sql):
    with engine.begin() as conn:
        result = conn.execute(text(sql))
        return result.fetchall() if result.returns_rows else None
