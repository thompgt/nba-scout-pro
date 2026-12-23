"""Lineup swap model (PyTorch): what happens to a team's margin if player B takes player A's minutes?

A factorization machine over the players on the floor, fitted per season on box-score minutes:

    strength(team-game) = sum_i w_i v_i  +  1/2 * ( ||sum_i w_i e_i||^2 - sum_i w_i^2 ||e_i||^2 )
    margin(home)        = hca + strength(home) - strength(away) + noise

with w_i = minutes / 48 (about 5 per side). v_i is a player's value (margin per 48), pulled toward his
network APM from pipeline/impact.py so the two models agree on the main effect. e_i is a small "fit"
vector: the pairwise term w_i w_j <e_i, e_j> says how well two players combine beyond their separate values.

Without play-by-play the exact five-man units are unknown, so fit is only roughly identified. The fit
penalty is chosen on held-out games, and the held-out error is compared with a value-only model (e = 0)
and logged to MLflow, so whether fit helps is measured, not assumed. An ensemble of bootstrap fits gives
the uncertainty. This is a predictive "what if", not a causal estimate like True Impact.

The swap itself is computed in the web app from the published values, fit vectors and team rotations
(see web/src/lib/swap.ts), so any pair can be compared without precomputing every pair.
"""
from __future__ import annotations

import logging

import duckdb
import numpy as np
import pandas as pd

from . import tracking
from .impact import GAME_TYPES, MIN_GAMES, team_games

log = logging.getLogger(__name__)

K = 4  # fit vector size
LAMBDA_VALUE = 80.0  # ridge toward the APM prior (the network model chooses ~80 on these seasons)
LAMBDA_FIT = (1.0, 10.0, 100.0, 1000.0)  # fit penalties tried on held-out games
HOLDOUT = 0.2
N_MEMBERS = 5
STEPS, LR = 600, 0.05
SEED = 42

MODEL_COLUMNS = {"player_member_key": "string", "player_id": "int64", "season": "string", "member": "int64",
                 "value": "float64", **{f"e{k}": "float64" for k in range(K)}}
ROTATION_COLUMNS = {"team_season_player_key": "string", "season": "string", "team_id": "int64",
                    "team_abbreviation": "string", "player_id": "int64", "games": "int64", "mpg": "float64"}


def design(logs: pd.DataFrame, tg: pd.DataFrame, idx: dict[int, int]):
    """Home and away minutes shares (games x players), home margin per game."""
    home = tg[tg.home == 1][["game_id", "team_id", "opp_id", "margin"]].reset_index(drop=True)
    g_index = {g: r for r, g in enumerate(home.game_id)}
    wh, wa = np.zeros((len(home), len(idx))), np.zeros((len(home), len(idx)))
    side = dict(zip(home.game_id, home.team_id))
    for row in logs[logs.game_id.isin(g_index)].itertuples(index=False):
        r = g_index[row.game_id]
        target = wh if row.team_id == side[row.game_id] else wa
        target[r, idx[row.player_id]] += row.min / 48
    return wh, wa, home.margin.to_numpy(float)


def strength(w, v, e):
    lin = w @ v
    s = w @ e
    pair = 0.5 * ((s ** 2).sum(1) - (w ** 2) @ (e ** 2).sum(1))
    return lin + pair


def fit(wh: np.ndarray, wa: np.ndarray, y: np.ndarray, prior: np.ndarray, lam_fit: float | None, seed: int):
    """Train one model. lam_fit=None trains the value-only baseline (no fit vectors)."""
    import torch

    torch.manual_seed(seed)
    Wh, Wa = torch.tensor(wh, dtype=torch.float64), torch.tensor(wa, dtype=torch.float64)
    Y, P = torch.tensor(y, dtype=torch.float64), torch.tensor(prior, dtype=torch.float64)
    v = P.clone().requires_grad_(True)
    hca = torch.zeros(1, dtype=torch.float64, requires_grad=True)
    e = (0.1 * torch.randn(len(prior), K, dtype=torch.float64)).requires_grad_(lam_fit is not None)
    params = [v, hca] + ([e] if lam_fit is not None else [])
    opt = torch.optim.Adam(params, lr=LR)
    for _ in range(STEPS):
        opt.zero_grad()
        ee = e if lam_fit is not None else torch.zeros_like(e)
        pred = hca + strength(Wh, v, ee) - strength(Wa, v, ee)
        loss = ((Y - pred) ** 2).sum() + LAMBDA_VALUE * ((v - P) ** 2).sum()
        if lam_fit is not None:
            loss = loss + lam_fit * (e ** 2).sum()
        loss.backward()
        opt.step()
    out_e = e.detach().numpy() if lam_fit is not None else np.zeros((len(prior), K))
    return v.detach().numpy(), out_e, float(hca.detach())


def predict(wh, wa, v, e, hca) -> np.ndarray:
    def s(w):
        sw = w @ e
        return w @ v + 0.5 * ((sw ** 2).sum(1) - (w ** 2) @ (e ** 2).sum(1))
    return hca + s(wh) - s(wa)


def rotations(logs: pd.DataFrame) -> pd.DataFrame:
    """Each team's typical rotation: minutes per team game for every player who played for it."""
    team_games_n = logs.groupby(["season", "team_id"]).game_id.nunique().rename("team_games")
    r = (logs.groupby(["season", "team_id", "player_id"])
         .agg(team_abbreviation=("team_abbreviation", "last"), games=("game_id", "nunique"), minutes=("min", "sum"))
         .join(team_games_n).reset_index())
    r["mpg"] = (r.minutes / r.team_games).round(3)
    r["team_season_player_key"] = r.team_id.astype(str) + "-" + r.season + "-" + r.player_id.astype(str)
    return r[list(ROTATION_COLUMNS)].astype(ROTATION_COLUMNS)


def season_model(logs: pd.DataFrame, prior: pd.Series) -> pd.DataFrame:
    logs = logs[logs.game_id.str[:3].isin(GAME_TYPES)].copy()
    tg = team_games(logs)
    if tg.game_id.nunique() < MIN_GAMES:
        log.warning("lineup swap: only %d games; skipping season", tg.game_id.nunique())
        return pd.DataFrame()
    players = sorted(logs.player_id.unique())
    idx = {p: i for i, p in enumerate(players)}
    wh, wa, y = design(logs, tg, idx)
    pri = prior.reindex(players).fillna(0.0).to_numpy(float)

    # choose the fit penalty on held-out games, against the value-only baseline
    rng = np.random.default_rng(SEED)
    test = rng.random(len(y)) < HOLDOUT
    tr = ~test
    v0, e0, h0 = fit(wh[tr], wa[tr], y[tr], pri, None, SEED)
    base_mse = float(np.mean((y[test] - predict(wh[test], wa[test], v0, e0, h0)) ** 2))
    scores = {}
    for lam in LAMBDA_FIT:
        v1, e1, h1 = fit(wh[tr], wa[tr], y[tr], pri, lam, SEED)
        scores[lam] = float(np.mean((y[test] - predict(wh[test], wa[test], v1, e1, h1)) ** 2))
        tracking.log_metrics({"holdout_mse_fit": scores[lam]}, step=int(lam))
    lam = min(scores, key=scores.get)
    log.info("lineup swap: holdout MSE value-only %.1f, with fit %.1f (lambda %.0f)", base_mse, scores[lam], lam)
    tracking.log_params({"k": K, "lambda_value": LAMBDA_VALUE, "lambda_fit_grid": LAMBDA_FIT, "holdout": HOLDOUT,
                         "members": N_MEMBERS, "steps": STEPS, "lr": LR, "seed": SEED})
    tracking.log_metrics({"lambda_fit": lam, "holdout_mse_value_only": base_mse, "holdout_mse_best": scores[lam],
                          "fit_gain": base_mse - scores[lam], "players": len(players), "games": len(y)})

    # ensemble on bootstrapped games, all data
    parts = []
    for m in range(N_MEMBERS):
        boot = np.random.default_rng(SEED + 1 + m).integers(0, len(y), len(y))
        v, e, _ = fit(wh[boot], wa[boot], y[boot], pri, lam, SEED + m)
        part = pd.DataFrame({"player_id": players, "member": m, "value": v.round(4)})
        for k in range(K):
            part[f"e{k}"] = e[:, k].round(4)
        parts.append(part)
    out = pd.concat(parts, ignore_index=True)
    tracking.log_metrics({"value_sd_across_members": float(out.groupby("player_id").value.std().median())})
    return out


def build_lineup(con: duckdb.DuckDBPyConnection) -> int:
    logs = con.sql("select player_id, game_id, season, game_date, team_id, team_abbreviation, matchup, min, pts "
                   "from silver.player_game_logs where min > 0").df()
    logs["game_date"] = pd.to_datetime(logs.game_date)
    prior = con.sql("select player_id, season, apm from gold.gold_player_true_impact").df()
    parts = []
    for season, slogs in logs.groupby("season"):
        with tracking.child_run(f"lineup swap {season}", {"model": "lineup_swap", "season": season}):
            p = prior[prior.season == season].set_index("player_id").apm
            out = season_model(slogs, p)
            if not out.empty:
                out["season"] = season
                parts.append(out)
                tracking.log_frame(out, "lineup_model.parquet")
    model = pd.concat([pd.DataFrame({c: pd.Series(dtype=t) for c, t in MODEL_COLUMNS.items()}), *parts], ignore_index=True)
    model["player_member_key"] = model.player_id.astype(str) + "-" + model.season + "-" + model.member.astype(str)
    model = model[list(MODEL_COLUMNS)].astype(MODEL_COLUMNS)
    rot = rotations(logs[logs.game_id.str[:3].isin(GAME_TYPES)])
    for name, df in (("gold_player_lineup_model", model), ("gold_team_rotations", rot)):
        con.register("_lineup", df)
        con.execute(f'create or replace table gold."{name}" as select * from _lineup')
        con.unregister("_lineup")
    return len(model)
