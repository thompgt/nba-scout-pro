"""An invented season, so the whole stack can run with no NBA data, API calls or cloud account.

Teams, players and results are made up, but shaped like nba_api output, so they go through the real pipeline: silver
checks, dbt, the models and publish. It is built in a temporary lake and only ever published to an empty database on
this machine or in the same Compose network, so it cannot mix with real data.
"""
from __future__ import annotations

import logging
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
from sqlalchemy import create_engine, text

from .bronze import write_bronze
from .catalog import get_catalog
from .config import Settings
from .db import is_local
from .gold import build_gold
from .publish import neon_url, publish
from .schemas import COUNTING
from .silver import build_silver

log = logging.getLogger(__name__)
SEASON = "2025-26"
TEAMS = {"ASH": "Ashford", "BRX": "Brixton", "CAL": "Calder", "DUN": "Dunmore", "ELM": "Elmwood", "FAR": "Farrow",
         "GLN": "Glenrock", "HAV": "Haverly"}
FIRST = ["Alden", "Bram", "Cato", "Dario", "Emric", "Finn", "Gael", "Hollis", "Ivo", "Jory", "Kellan", "Lorcan"]
LAST = ["Vance", "Okoro", "Lindqvist", "Marsh", "Petrov", "Quill", "Rourke", "Santoro"]
MEETINGS = 8  # games between each pair of teams: 56 per team
# Per 36 minutes: 2-point attempts, 3-point attempts, free throws, offensive and defensive rebounds, assists,
# turnovers, steals, blocks; then the share of 2-point attempts at the rim
ROLES = {
    "creator": ([11, 7.5, 6, 0.6, 4.2, 8.5, 3.6, 1.3, 0.3], 0.40),
    "scorer": ([12, 6.5, 5.5, 0.8, 4.0, 4.0, 2.4, 1.0, 0.4], 0.30),
    "shooter": ([3.5, 8.5, 1.4, 0.4, 3.4, 2.2, 1.1, 1.0, 0.3], 0.35),
    "wing": ([6, 4.5, 2.2, 1.2, 4.8, 2.4, 1.4, 1.8, 0.7], 0.45),
    "stretch big": ([7, 5.5, 2.6, 1.6, 7.0, 2.4, 1.6, 0.8, 1.3], 0.45),
    "rim big": ([10, 0.2, 4.5, 4.0, 8.5, 1.6, 1.8, 0.8, 2.3], 0.75),
    "point guard": ([6.5, 4.5, 2.2, 0.5, 3.4, 7.8, 2.4, 1.6, 0.2], 0.35),
    "post scorer": ([13, 1.2, 5.5, 2.6, 6.8, 3.0, 2.4, 0.7, 1.1], 0.60),
}
MINUTES = [35, 33, 32, 30, 28, 22, 19, 16, 14, 11, 9, 6]  # by depth-chart position


def _players(rng: np.random.Generator) -> pd.DataFrame:
    roles = list(ROLES)
    rows = []
    for t, team in enumerate(TEAMS):
        for slot, minutes in enumerate(MINUTES):
            i = t * len(MINUTES) + slot
            rows.append({
                "PLAYER_ID": 990_000_000 + i,  # far above real ids, so no real player's photo is shown
                "PLAYER_NAME": f"{FIRST[slot]} {LAST[(t + slot) % len(LAST)]}",
                "TEAM_ID": 990_000 + t, "TEAM_ABBREVIATION": team, "AGE": float(rng.integers(20, 36)),
                "role": roles[(slot + t) % len(roles)], "minutes": minutes,
                "skill": rng.normal(0.35 - 0.07 * slot, 0.35),  # better players tend to play more
                "style": rng.lognormal(0, 0.18, 9)})
    return pd.DataFrame(rows)


def _box(rng: np.random.Generator, p: pd.Series, minutes: float, opponent: float) -> dict[str, int]:
    rates = np.array(ROLES[p.role][0]) * p.style * minutes / 36
    fg2a, fg3a, fta, oreb, dreb, ast, tov, stl, blk = rng.poisson(rates)
    edge = 0.05 * p.skill - 0.03 * opponent
    fg2m = rng.binomial(fg2a, np.clip(0.53 + edge, 0.2, 0.8))
    fg3m = rng.binomial(fg3a, np.clip(0.36 + edge, 0.1, 0.6))
    ftm = rng.binomial(fta, np.clip(0.77 + edge, 0.4, 0.95))
    box = {"FGM": fg2m + fg3m, "FGA": fg2a + fg3a, "FG3M": fg3m, "FG3A": fg3a, "FTM": ftm, "FTA": fta, "OREB": oreb,
           "DREB": dreb, "REB": oreb + dreb, "AST": ast, "TOV": tov, "STL": stl, "BLK": blk,
           "PF": rng.poisson(2.5 * minutes / 36), "PTS": 2 * fg2m + 3 * fg3m + ftm}
    return {k: int(v) for k, v in box.items()}


def _schedule(rng: np.random.Generator) -> list[tuple[str, str]]:
    pairs = [(a, b) for a in TEAMS for b in TEAMS if a != b]  # each pair once at home, once away
    games = pairs * (MEETINGS // 2)
    return [games[i] for i in rng.permutation(len(games))]


def _game_logs(rng: np.random.Generator, players: pd.DataFrame) -> pd.DataFrame:
    rosters = {t: list(g.itertuples()) for t, g in players.groupby("TEAM_ABBREVIATION")}
    rows = []
    schedule = _schedule(rng)
    for g, (home, away) in enumerate(schedule):
        date = pd.Timestamp("2025-10-22") + pd.Timedelta(days=160 * g // len(schedule))
        active, minutes = {}, {}
        for team in (home, away):
            active[team] = [p for p in rosters[team] if rng.random() > 0.15]  # injuries and rest
            m = np.array([p.minutes for p in active[team]]) * rng.lognormal(0, 0.12, len(active[team]))
            for _ in range(20):  # 240 team minutes, at most 46 each: the excess goes to the others
                m = np.minimum(m * 240 / m.sum(), 46)
            minutes[team] = m
        strength = {t: np.average([p.skill for p in active[t]], weights=minutes[t]) for t in (home, away)}
        lines = {t: [_box(rng, p, m, strength[away if t == home else home])
                     for p, m in zip(active[t], minutes[t], strict=True)] for t in (home, away)}
        score = {t: sum(line["PTS"] for line in lines[t]) for t in (home, away)}
        if score[home] == score[away]:  # no ties: one more free throw for the home team
            for stat in ("FTM", "FTA", "PTS"):
                lines[home][0][stat] += 1
            score[home] += 1
        for team, other in ((home, away), (away, home)):
            margin = score[team] - score[other]
            for p, m, line in zip(active[team], minutes[team], lines[team], strict=True):
                on_court = margin * m / 48 + 2 * (p.skill - strength[team]) * m / 48 + rng.normal(0, 5)
                rows.append({
                    "PLAYER_ID": p.PLAYER_ID, "PLAYER_NAME": p.PLAYER_NAME, "TEAM_ID": p.TEAM_ID,
                    "TEAM_ABBREVIATION": team, "GAME_ID": f"00225{g:05d}", "GAME_DATE": date.isoformat(),
                    "MATCHUP": f"{team} vs. {other}" if team == home else f"{team} @ {other}",
                    "WL": "W" if margin > 0 else "L", "MIN": round(float(m), 1), **line,
                    "PLUS_MINUS": float(round(on_court))})
    return pd.DataFrame(rows)


def _season_totals(players: pd.DataFrame, logs: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    keys = ["PLAYER_ID", "PLAYER_NAME", "TEAM_ID", "TEAM_ABBREVIATION"]
    base = logs.groupby(keys, as_index=False)[["MIN", *COUNTING, "PLUS_MINUS"]].sum()
    base["GP"] = base.PLAYER_ID.map(logs.PLAYER_ID.value_counts())
    base["AGE"] = base.PLAYER_ID.map(players.set_index("PLAYER_ID").AGE)
    for pct, made, tried in (("FG_PCT", "FGM", "FGA"), ("FG3_PCT", "FG3M", "FG3A"), ("FT_PCT", "FTM", "FTA")):
        base[pct] = (base[made] / base[tried].where(base[tried] > 0)).fillna(0)

    # What the team did in the player's games, scaled to his minutes: the base of every rate stat
    team = logs.groupby(["GAME_ID", "TEAM_ID"], as_index=False)[COUNTING].sum()
    mine = logs[["GAME_ID", "TEAM_ID", "PLAYER_ID", "MIN"]].merge(team, on=["GAME_ID", "TEAM_ID"])
    t = mine[COUNTING].mul(mine.MIN / 48, axis=0).groupby(mine.PLAYER_ID).sum().loc[base.PLAYER_ID].reset_index()
    used = base.FGA + 0.44 * base.FTA + base.TOV
    poss = t.FGA + 0.44 * t.FTA + t.TOV - t.OREB
    net = 100 * base.PLUS_MINUS / poss
    advanced = pd.DataFrame({
        "PLAYER_ID": base.PLAYER_ID, "POSS": poss.round().astype(int), "PACE": 48 * poss / base.MIN,
        "OFF_RATING": 100 * t.PTS / poss, "DEF_RATING": 100 * t.PTS / poss - net, "NET_RATING": net,
        "TS_PCT": base.PTS / (2 * (base.FGA + 0.44 * base.FTA)),
        "EFG_PCT": (base.FGM + 0.5 * base.FG3M) / base.FGA,
        "USG_PCT": used / (t.FGA + 0.44 * t.FTA + t.TOV),
        "AST_PCT": base.AST / (t.FGM - base.FGM), "OREB_PCT": base.OREB / (t.OREB + t.DREB) * 2,
        "DREB_PCT": base.DREB / (t.OREB + t.DREB), "REB_PCT": base.REB / (2 * (t.OREB + t.DREB)),
        "PIE": 0.1 * base.PTS / t.PTS * 5}).round(4)
    return base, advanced


def _shots(rng: np.random.Generator, players: pd.DataFrame, logs: pd.DataFrame) -> pd.DataFrame:
    """One row per attempt in the game logs, so shot charts add up to the box scores."""
    rim_share = players.set_index("PLAYER_ID").role.map(lambda r: ROLES[r][1])
    parts = []
    for three in (True, False):
        tried = logs.FG3A if three else logs.FGA - logs.FG3A
        made = logs.FG3M if three else logs.FGM - logs.FG3M
        rows = logs.loc[logs.index.repeat(tried), ["GAME_ID", "GAME_DATE", "PLAYER_ID", "TEAM_ID"]]
        nth = rows.groupby(level=0).cumcount()
        n = len(rows)
        angle = rng.uniform(0.12 * np.pi, 0.88 * np.pi, n)
        if three:
            feet, zone = rng.uniform(24.5, 27.5, n), np.full(n, "Above the Break 3")
            corner = rng.random(n) < 0.25
        else:
            rim = rng.random(n) < rows.PLAYER_ID.map(rim_share).to_numpy()
            feet = np.where(rim, rng.uniform(0, 4, n), rng.uniform(4, 21, n))
            zone = np.where(feet < 4, "Restricted Area", np.where(feet < 14, "In The Paint (Non-RA)", "Mid-Range"))
            corner = np.zeros(n, dtype=bool)
        side = rng.choice([-1, 1], n)
        x = np.where(corner, side * rng.uniform(222, 238, n), 10 * feet * np.cos(angle))
        y = np.where(corner, rng.uniform(-30, 80, n), 10 * feet * np.sin(angle))
        parts.append(rows.assign(
            SHOT_TYPE="3PT Field Goal" if three else "2PT Field Goal",
            SHOT_ZONE_BASIC=np.where(corner, np.where(side < 0, "Right Corner 3", "Left Corner 3"), zone),
            SHOT_DISTANCE=(np.hypot(x, y) / 10).astype(int), LOC_X=x.astype(int), LOC_Y=y.astype(int),
            SHOT_MADE_FLAG=(nth < made.loc[rows.index]).astype(int), PERIOD=rng.integers(1, 5, n)))
    shots = pd.concat(parts, ignore_index=True)
    return shots.assign(GAME_EVENT_ID=shots.groupby("GAME_ID").cumcount() + 1)


def sample_frames(seed: int = 7) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    players = _players(rng)
    logs = _game_logs(rng, players)
    base, advanced = _season_totals(players, logs)
    return {"player_season_base": base, "player_season_advanced": advanced, "player_game_logs": logs,
            "shots": _shots(rng, players, logs)}


def publish_sample() -> None:
    url = neon_url()
    if not is_local(url.host):
        raise SystemExit("Sample data only goes to a local database, and this one is not")
    engine = create_engine(url)
    try:
        with engine.connect() as conn:
            if conn.execute(text("select exists (select from gold.publish_log)")).scalar_one():
                log.info("the database already has a build: nothing to do")
                return
    finally:
        engine.dispose()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:  # Windows keeps some files open
        settings = Settings(lake_root=Path(tmp))
        catalog = get_catalog(settings)
        for endpoint, frame in sample_frames().items():
            write_bronze(settings, endpoint, SEASON, frame)
        build_silver(settings, catalog, SEASON)
        build_gold(settings, catalog)
        publish(settings, catalog)
