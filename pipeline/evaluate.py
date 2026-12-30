"""Held-out benchmark for the impact ratings: which rating best predicts games it has not seen?

Regular-season games are split by date. Each rating is fitted only on games before a test block and predicts
that block's margins from pre-game expected minutes, so nothing from a test game reaches its own prediction.
Ratings live on different scales, so each is calibrated (intercept and slope) on earlier test blocks only;
the first CALIBRATION_BLOCKS blocks are therefore never scored.

The score is RMSE in points of margin. Every rating is compared with the current model on the same games, with a
95% interval from resampling whole game days. A new model should replace the current one only if it wins here:
add it to RATINGS and run `python -m pipeline evaluate --season 2025-26`.

One simplification: who plays is taken as known before tip-off. It is the same for every rating.
"""
from __future__ import annotations

import json
import logging
from collections.abc import Callable
from datetime import UTC, datetime

import numpy as np
import pandas as pd
from joblib import Parallel, delayed
from pyiceberg.catalog import Catalog
from pyiceberg.expressions import EqualTo

from .config import Settings, safe_child, validate_season
from .impact import expected_minutes, network_apm, team_games

log = logging.getLogger(__name__)

CURRENT = "impact"
BLOCKS, FIRST_TEST_SHARE, CALIBRATION_BLOCKS = 7, 0.3, 2
MIN_GAMES = 300
UNSEEN_MINUTES = 10.0  # a player's first game: no history, and his season mean would leak the future
SHRINK_MINUTES = 500  # phantom minutes at zero, so a hot 20-minute stint does not lead the league
N_BOOT, SEED, MAX_WORKERS = 2000, 42, 4

Rating = Callable[[pd.DataFrame, pd.DataFrame], dict[str, pd.Series]]


def network_ratings(logs: pd.DataFrame, tg: pd.DataFrame) -> dict[str, pd.Series]:
    fit = network_apm(logs, tg, split=False).set_index("player_id")
    return {CURRENT: fit.apm, "box_prior": fit.box_prior}


def plus_minus_ratings(logs: pd.DataFrame, tg: pd.DataFrame) -> dict[str, pd.Series]:
    total = logs.groupby("player_id")[["plus_minus", "min"]].sum()
    return {"plus_minus_per_48": total.plus_minus * 48 / (total["min"] + SHRINK_MINUTES)}


# Each entry takes (player logs, team games) and returns {name: points of margin per 48, by player_id}.
RATINGS: tuple[Rating, ...] = (network_ratings, plus_minus_ratings)


def pregame_minutes(logs: pd.DataFrame) -> pd.Series:
    """Expected minutes from earlier games only, scaled so each team-game sums to 240. Aligned to `logs`."""
    first = ~logs.sort_values(["game_date", "game_id"]).duplicated("player_id").reindex(logs.index)
    exp = logs[["player_id", "game_id"]].merge(
        expected_minutes(logs)[["player_id", "game_id", "exp_min"]], on=["player_id", "game_id"], how="left").exp_min
    exp = pd.Series(np.where(first, UNSEEN_MINUTES, exp), index=logs.index)
    return exp / exp.groupby([logs.game_id, logs.team_id]).transform("sum") * 240


def predict_block(logs, tg, minutes, start, end, block: int, ratings: tuple[Rating, ...]) -> pd.DataFrame:
    """Raw (uncalibrated) home-margin predictions for games in [start, end), fitted on games before start."""
    train, train_games = logs[logs.game_date < start], tg[tg.game_date < start]
    inside = (logs.game_date >= start) & (logs.game_date < end)
    test, test_min = logs[inside], minutes[inside]
    home = tg[(tg.game_date >= start) & (tg.game_date < end) & (tg.home == 1)]
    out = home[["game_id", "game_date", "margin"]].reset_index(drop=True).assign(block=block, home_court=0.0)
    average = train_games.groupby("team_id").margin.mean()
    out["team_average"] = (home.team_id.map(average).fillna(0) - home.opp_id.map(average).fillna(0)).to_numpy()
    for rate in ratings:
        for name, value in rate(train, train_games).items():
            strength = (test.player_id.map(value).fillna(0) * test_min / 48).groupby([test.game_id, test.team_id]).sum()
            own, other = (strength.reindex(pd.MultiIndex.from_arrays([home.game_id, home[side]])).to_numpy()
                          for side in ("team_id", "opp_id"))
            out[name] = own - other
    return out


def predictions(logs: pd.DataFrame, ratings: tuple[Rating, ...] = RATINGS, n_jobs: int = MAX_WORKERS) -> pd.DataFrame:
    logs = logs[logs.game_id.str[:3] == "002"].reset_index(drop=True)
    tg = team_games(logs)
    if tg.game_id.nunique() < MIN_GAMES:
        raise ValueError(f"need at least {MIN_GAMES} regular-season games, found {tg.game_id.nunique()}")
    dates = np.sort(tg[tg.home == 1].game_date.to_numpy())
    cuts = [pd.Timestamp(dates[int(q * (len(dates) - 1))]) for q in np.linspace(FIRST_TEST_SHARE, 1, BLOCKS + 1)]
    cuts[-1] += pd.Timedelta(days=1)
    minutes = pregame_minutes(logs)
    parts = Parallel(n_jobs=n_jobs)(delayed(predict_block)(logs, tg, minutes, cuts[i], cuts[i + 1], i, ratings)
                                    for i in range(BLOCKS))
    return pd.concat(parts, ignore_index=True)


def calibrated_errors(raw: pd.DataFrame) -> pd.DataFrame:
    """Prediction error per scored game and rating; each block is calibrated on the blocks before it."""
    names = [c for c in raw.columns if c not in ("game_id", "game_date", "margin", "block")]
    parts = []
    for block in range(CALIBRATION_BLOCKS, BLOCKS):
        past, now = raw[raw.block < block], raw[raw.block == block]
        err = now[["game_id", "game_date"]].copy()
        for name in names:
            if past[name].std() < 1e-9:  # constant prediction: only the average home margin is known
                err[name] = now.margin - past.margin.mean()
            else:
                slope, intercept = np.polyfit(past[name], past.margin, 1)
                err[name] = now.margin - (intercept + slope * now[name])
        parts.append(err)
    return pd.concat(parts, ignore_index=True)


def score(errors: pd.DataFrame) -> pd.DataFrame:
    """RMSE per rating, and its difference from the current model (positive = worse than the current model)."""
    sq = errors.drop(columns=["game_id", "game_date"]) ** 2
    days = [np.asarray(i) for i in errors.groupby("game_date").indices.values()]
    rng = np.random.default_rng(SEED)
    boots = np.empty((N_BOOT, sq.shape[1]))
    for b in range(N_BOOT):
        idx = np.concatenate([days[d] for d in rng.integers(0, len(days), len(days))])
        boots[b] = np.sqrt(sq.to_numpy()[idx].mean(axis=0))
    boots = pd.DataFrame(boots, columns=sq.columns)
    gap = boots.sub(boots[CURRENT], axis=0)
    rmse = np.sqrt(sq.mean())
    return pd.DataFrame({"rmse": rmse, "vs_current": rmse - rmse[CURRENT], "vs_current_lo": gap.quantile(0.025),
                         "vs_current_hi": gap.quantile(0.975)}).sort_values("rmse")


def evaluate_season(settings: Settings, catalog: Catalog, season: str) -> pd.DataFrame:
    validate_season(season)
    logs = catalog.load_table("silver.player_game_logs").scan(row_filter=EqualTo("season", season)).to_pandas()
    logs["game_date"] = pd.to_datetime(logs.game_date)
    errors = calibrated_errors(predictions(logs))
    table = score(errors)
    now = datetime.now(UTC)
    path = safe_child(settings.lake_root, "evaluations", f"{season}_{now:%Y%m%dT%H%M%SZ}.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    result = {"season": season, "created_at": now.isoformat(), "games": len(errors),
              "ratings": json.loads(table.round(4).to_json(orient="index"))}
    path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    log.info("held-out margin error, %s, %d games (vs_current > 0 is worse than the current model):\n%s\nsaved %s",
             season, len(errors), table.round(2).to_string(), path)
    return table
