"""True Impact: how much a player moves his team's scoring margin, after adjusting for who is around him.

Raw plus-minus and net rating credit a player with his teammates' quality: a star on a thin roster (or one
whose co-stars keep missing games) looks worse than he is, and a role player next to an MVP looks better.
Here the question is causal: "what does this team's margin look like with this player available versus
without him, holding the supporting cast, the opponent and the schedule fixed?"

Unit: one team-game of the player's team (regular season and playoffs) from his first game for that team
until he leaves it. Treatment D = 1 if he played. Outcome Y = team points minus opponent points.

Confounders X, all known before tip-off or not caused by the player's own availability:
- mate_talent:    sum of the season Game Score of the teammates who played (the supporting cast that night)
- mate_top3:      how many of his three best teammates played
- opp_talent:     sum of the season Game Score of the opponents who played
- opp_strength:   opponent's average margin in its other games (leave-this-game-out)
- home, rest_days, b2b, playoff, game_index (time in season)

Two independent estimators of the same estimand (points of margin per game from him playing):
1. Propensity score matching: logistic P(D=1|X), 1-nearest-neighbour on the logit with a caliper, both
   directions (ATT and ATC, combined into an ATE), percentile-bootstrap 90% interval, covariate balance.
2. Double / debiased ML (Chernozhukov et al. 2018), partially linear model Y = theta*D + g(X) + e:
   gradient boosted nuisances E[Y|X] and E[D|X], 5-fold cross-fitting, repeated over 3 splits (median),
   Neyman-orthogonal score and its analytic standard error.

Effects are only identifiable when a player both played and missed games, so players with fewer than
MIN_OFF missed games get the descriptive columns but no causal estimate.
"""
from __future__ import annotations

import logging

import duckdb
import numpy as np
import pandas as pd
from joblib import Parallel, delayed
from sklearn.ensemble import GradientBoostingClassifier, GradientBoostingRegressor
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold
from sklearn.preprocessing import StandardScaler

log = logging.getLogger(__name__)

FEATURES = ["mate_talent", "mate_top3", "opp_talent", "opp_strength", "home", "rest_days", "b2b", "playoff",
            "game_index"]
MIN_ON, MIN_OFF = 10, 5
N_BOOT, DML_FOLDS, DML_REPEATS = 200, 5, 3
CALIPER_SD = 0.25
Z90 = 1.645
SEED = 42

OUTPUT_COLUMNS = {
    "player_season_key": "string", "player_id": "int64", "season": "string", "player_name": "string",
    "team_abbreviation": "string", "games_on": "int64", "games_off": "int64", "identifiable": "bool",
    "plus_minus_pg": "float64", "net_rating": "float64", "on_margin": "float64", "off_margin": "float64",
    "naive_on_off": "float64", "cast_talent_on": "float64", "cast_pctl": "float64",
    "psm_ate": "float64", "psm_lo": "float64", "psm_hi": "float64", "psm_matched_share": "float64",
    "smd_before": "float64", "smd_after": "float64",
    "dml_theta": "float64", "dml_se": "float64", "dml_lo": "float64", "dml_hi": "float64",
    "overlap_min": "float64", "overlap_max": "float64", "true_impact": "float64",
}


def game_score(df: pd.DataFrame) -> pd.Series:
    """John Hollinger's Game Score: a box-score summary that never touches plus-minus (so no circularity)."""
    return (df.pts + 0.4 * df.fgm - 0.7 * df.fga - 0.4 * (df.fta - df.ftm) + 0.7 * df.oreb + 0.3 * df.dreb
            + df.stl + 0.7 * df.ast + 0.7 * df.blk - 0.4 * df.pf - df.tov)


def team_games(logs: pd.DataFrame) -> pd.DataFrame:
    """One row per team per game with margin, opponent, home flag and rest."""
    tg = (logs.groupby(["season", "game_id", "team_id"], as_index=False)
          .agg(pts=("pts", "sum"), game_date=("game_date", "first"), matchup=("matchup", "first")))
    opp = tg[["game_id", "team_id", "pts"]].rename(columns={"team_id": "opp_id", "pts": "opp_pts"})
    tg = tg.merge(opp, on="game_id")
    tg = tg[tg.team_id != tg.opp_id].copy()
    tg["margin"] = tg.pts - tg.opp_pts
    tg["home"] = tg.matchup.str.contains("vs.", regex=False).astype(int)
    tg["playoff"] = tg.game_id.str[:3].isin(["004", "005"]).astype(int)  # 004 playoffs, 005 play-in
    tg = tg.sort_values(["team_id", "game_date"])
    rest = tg.groupby("team_id").game_date.diff().dt.days
    tg["rest_days"] = rest.fillna(3).clip(upper=4)
    tg["b2b"] = (tg.rest_days <= 1).astype(int)
    tg["game_index"] = tg.groupby(["season", "team_id"]).cumcount() / 82.0
    # opponent strength: its mean margin over its *other* games, so this game's result never leaks in.
    # The opponent's margin in this game is simply -margin.
    sums = tg.groupby(["season", "team_id"]).margin.agg(["sum", "count"]).rename(columns={"sum": "s", "count": "n"})
    tg = tg.join(sums, on=["season", "opp_id"])
    tg["opp_strength"] = (tg.s + tg.margin) / (tg.n - 1).clip(lower=1)
    return tg.drop(columns=["s", "n", "matchup"]).reset_index(drop=True)


# ---------------------------------------------------------------------------------------- estimators
def _smd(x: np.ndarray, d: np.ndarray, w: np.ndarray | None = None) -> float:
    """Largest absolute standardized mean difference across features (balance diagnostic)."""
    w = np.ones(len(d)) if w is None else w
    out = 0.0
    for j in range(x.shape[1]):
        t, c = x[d == 1, j], x[d == 0, j]
        wt, wc = w[d == 1], w[d == 0]
        if wt.sum() == 0 or wc.sum() == 0:
            continue
        pooled = np.sqrt((t.var() + c.var()) / 2)
        if pooled < 1e-9:
            continue
        out = max(out, abs(np.average(t, weights=wt) - np.average(c, weights=wc)) / pooled)
    return float(out)


def _propensity(x: np.ndarray, d: np.ndarray) -> np.ndarray:
    xs = StandardScaler().fit_transform(x)
    p = LogisticRegression(alpha=2.0, max_iter=500).fit(xs, d).predict_proba(xs)[:, 1]
    return np.clip(p, 0.01, 0.99)


def _match_ate(y: np.ndarray, d: np.ndarray, p: np.ndarray) -> tuple[float, np.ndarray, float]:
    """1-NN matching on the logit propensity, with replacement, both directions. Returns (ATE, match weights,
    share of units that found a match inside the caliper)."""
    logit = np.log(p / (1 - p))
    caliper = CALIPER_SD * logit.std() if logit.std() > 0 else np.inf
    w = np.zeros(len(d))
    effects, sizes, matched = [], [], 0
    for src, dst, sign in ((1, 0, 1), (0, 1, -1)):  # ATT: treated vs matched controls; ATC: controls vs treated
        si, di = np.flatnonzero(d == src), np.flatnonzero(d == dst)
        dist = np.abs(logit[si, None] - logit[None, di])
        nn = dist.argmin(axis=1)
        ok = dist[np.arange(len(si)), nn] <= caliper
        if not ok.any():
            continue
        matched += ok.sum()
        effects.append(sign * (y[si[ok]] - y[di[nn[ok]]]).mean())
        sizes.append(ok.sum())
        w[si[ok]] += 1
        np.add.at(w, di[nn[ok]], 1)
    if not effects:
        return np.nan, w, 0.0
    return float(np.average(effects, weights=sizes)), w, matched / len(d)


def psm(x: np.ndarray, y: np.ndarray, d: np.ndarray, rng: np.random.Generator) -> dict:
    p = _propensity(x, d)
    ate, w, share = _match_ate(y, d, p)
    boots = []
    for _ in range(N_BOOT):  # resample within arms so both arms always exist
        idx = np.concatenate([rng.choice(np.flatnonzero(d == k), (d == k).sum()) for k in (0, 1)])
        est, _, _ = _match_ate(y[idx], d[idx], _propensity(x[idx], d[idx]))
        if np.isfinite(est):
            boots.append(est)
    lo, hi = np.percentile(boots, [5, 95]) if len(boots) > 20 else (np.nan, np.nan)
    return {"psm_ate": ate, "psm_lo": lo, "psm_hi": hi, "psm_matched_share": share,
            "smd_before": _smd(x, d), "smd_after": _smd(x, d, w),
            "overlap_min": float(p.min()), "overlap_max": float(p.max())}


def dml(x: np.ndarray, y: np.ndarray, d: np.ndarray, seed: int) -> dict:
    """Partially linear DML with cross-fitting; median over repeated splits (Chernozhukov et al., sec. 3.4)."""
    folds = min(DML_FOLDS, int((d == 0).sum()))
    thetas, variances = [], []
    for r in range(DML_REPEATS):
        y_hat, d_hat = np.zeros(len(y)), np.zeros(len(y))
        for tr, te in StratifiedKFold(folds, shuffle=True, random_state=seed + r).split(x, d):
            gy = GradientBoostingRegressor(n_estimators=80, max_depth=2, learning_rate=0.05, subsample=0.8,
                                           random_state=seed)
            gd = GradientBoostingClassifier(n_estimators=80, max_depth=2, learning_rate=0.05, subsample=0.8,
                                            random_state=seed)
            y_hat[te] = gy.fit(x[tr], y[tr]).predict(x[te])
            d_hat[te] = gd.fit(x[tr], d[tr]).predict_proba(x[te])[:, 1]
        u, v = y - y_hat, d - np.clip(d_hat, 0.02, 0.98)
        theta = (v * u).sum() / (v * v).sum()
        psi = (u - theta * v) * v
        var = (psi ** 2).mean() / (v * v).mean() ** 2 / len(y)
        thetas.append(theta)
        variances.append(var)
    theta = float(np.median(thetas))
    # median-aggregated variance includes the spread across splits
    se = float(np.sqrt(np.median(np.asarray(variances) + (np.asarray(thetas) - theta) ** 2)))
    return {"dml_theta": theta, "dml_se": se, "dml_lo": theta - Z90 * se, "dml_hi": theta + Z90 * se}


# ---------------------------------------------------------------------------------------- per player
def player_design(pid: int, season_logs: pd.DataFrame, tg: pd.DataFrame, value: pd.Series) -> tuple[pd.DataFrame, str]:
    """Team-game design matrix for one player on his main team, plus that team's abbreviation."""
    mine = season_logs[season_logs.player_id == pid]
    team_id = mine.team_id.mode().iat[0]
    abbr = mine.loc[mine.team_id == team_id, "team_abbreviation"].iat[0]
    # the window opens at the team's first game (so early-season injuries count as missed games), unless he
    # arrived by trade, and closes when he first plays for another team
    first_here = mine.loc[mine.team_id == team_id, "game_date"].min()
    earlier_elsewhere = mine[(mine.team_id != team_id) & (mine.game_date < first_here)]
    start = first_here if len(earlier_elsewhere) else pd.Timestamp.min
    later_elsewhere = mine[(mine.team_id != team_id) & (mine.game_date > first_here)].game_date
    end = later_elsewhere.min() if len(later_elsewhere) else pd.Timestamp.max

    games = tg[(tg.team_id == team_id) & (tg.game_date >= start) & (tg.game_date < end)].copy()
    played = season_logs[season_logs.game_id.isin(games.game_id)]
    roster = played[(played.team_id == team_id) & (played.player_id != pid)]
    mate_val = roster.player_id.map(value).fillna(0)
    top3 = value[value.index.isin(roster.player_id.unique())].nlargest(3).index
    mates = (roster.assign(v=mate_val, top=roster.player_id.isin(top3))
             .groupby("game_id").agg(mate_talent=("v", "sum"), mate_top3=("top", "sum")))
    opps = played[played.team_id != team_id]
    opp = opps.assign(v=opps.player_id.map(value).fillna(0)).groupby("game_id").v.sum().rename("opp_talent")
    games = games.join(mates, on="game_id").join(opp, on="game_id").fillna({"mate_talent": 0, "mate_top3": 0,
                                                                          "opp_talent": 0})
    games["d"] = games.game_id.isin(mine.game_id).astype(int)
    return games, abbr


def estimate_player(pid: int, season_logs: pd.DataFrame, tg: pd.DataFrame, value: pd.Series) -> dict:
    games, abbr = player_design(pid, season_logs, tg, value)
    mine = season_logs[(season_logs.player_id == pid) & season_logs.game_id.isin(games.game_id)]
    on, off = games[games.d == 1], games[games.d == 0]
    row = {"player_id": pid, "team_abbreviation": abbr, "games_on": len(on), "games_off": len(off),
           "plus_minus_pg": mine.plus_minus.mean(),
           "on_margin": on.margin.mean() if len(on) else np.nan,
           "off_margin": off.margin.mean() if len(off) else np.nan,
           "cast_talent_on": on.mate_talent.mean() if len(on) else np.nan}
    row["naive_on_off"] = row["on_margin"] - row["off_margin"]
    row["identifiable"] = len(on) >= MIN_ON and len(off) >= MIN_OFF
    if row["identifiable"]:
        x = games[FEATURES].to_numpy(float)
        y, d = games.margin.to_numpy(float), games.d.to_numpy(int)
        rng = np.random.default_rng(SEED + pid % 100_000)
        row |= psm(x, y, d, rng)
        row |= dml(x, y, d, SEED)
        row["true_impact"] = np.nanmean([row["psm_ate"], row["dml_theta"]])
    return row


def season_impact(logs: pd.DataFrame, profiles: pd.DataFrame, n_jobs: int = -1) -> pd.DataFrame:
    # regular season (002), playoffs (004) and play-in (005); drop preseason (001) and All-Star (003) games
    logs = logs[logs.game_id.str[:3].isin(["002", "004", "005"])].copy()
    logs["gmsc"] = game_score(logs)
    tg = team_games(logs)
    value = logs.groupby("player_id").gmsc.mean()  # season talent: average Game Score when playing
    pids = [p for p in profiles.player_id.astype(int) if p in set(logs.player_id)]
    rows = Parallel(n_jobs=n_jobs)(delayed(estimate_player)(p, logs, tg, value) for p in pids)
    out = pd.DataFrame(rows)
    if out.empty:
        return out
    out = out.merge(profiles[["player_id", "player_season_key", "season", "player_name", "net_rating"]],
                    on="player_id")
    out["cast_pctl"] = (out.cast_talent_on.rank(pct=True) * 100).round(1)
    return out


def empty_frame() -> pd.DataFrame:
    return pd.DataFrame({c: pd.Series(dtype=t) for c, t in OUTPUT_COLUMNS.items()})


def build_impact(con: duckdb.DuckDBPyConnection, n_jobs: int = -1) -> int:
    logs = con.sql("select * from silver.player_game_logs").df()
    profiles = con.sql("select player_season_key, player_id, season, player_name, net_rating "
                       "from gold.gold_player_season_profile where is_qualified").df()
    logs["game_date"] = pd.to_datetime(logs.game_date)
    parts = []
    for season, plogs in logs.groupby("season"):
        prof = profiles[profiles.season == season]
        if prof.empty:
            continue
        log.info("true impact %s: estimating %d players", season, len(prof))
        parts.append(season_impact(plogs, prof, n_jobs))
    out = pd.concat([empty_frame(), *parts], ignore_index=True)[list(OUTPUT_COLUMNS)].astype(OUTPUT_COLUMNS)
    float_cols = [c for c, t in OUTPUT_COLUMNS.items() if t == "float64"]
    out[float_cols] = out[float_cols].round(3)
    con.register("_impact", out)
    con.execute("create or replace table gold.gold_player_true_impact as select * from _impact")
    con.unregister("_impact")
    return int(out.identifiable.sum())
