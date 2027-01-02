"""True Impact: a player's effect on his team's scoring margin with every teammate and opponent held constant.

A season is a graph: players are nodes, and every team-game connects the ~10 players on each side (teammates)
and the ~20 across the court (opponents), weighted by the minutes they shared. Plus-minus reads one node in
isolation and so credits a player with his neighbours. Instead, every node is estimated jointly, three ways:

B. Network adjusted plus-minus (the primary estimate)
   Without play-by-play we do not see the five-man units, but box-score minutes tell us how much of each
   player's time he could have shared with each teammate and opponent. Two kinds of equation per team-game:
     game:   margin = hca + sum_own (m_i/48) b_i - sum_opp (m_k/48) b_k
     player: plus_minus_i * 48/m_i = hca + b_i + sum_teammates s_ij b_j - sum_opp (m_k/48) b_k
   with s_ij = min(1, 4 m_j / sum_{j!=i} m_j), the expected share of i's floor time that teammate j was on
   (random-overlap approximation; it sums to the 4 other teammates on court). This gives ~10 equations per
   team-game instead of 1. All ~550 coefficients are solved together by ridge regression (weighted by minutes),
   shrunk toward a box-score prior (a second-stage regression of first-pass coefficients on per-48 box stats),
   with the penalty chosen by game-grouped cross-validation. Each training fold learns its own prior, so the
   prior never sees the games being scored. b_i = team margin per 48 minutes he is on court.
   Offense/defense: the same network on team points scored and allowed (game-level only, so rough), then
   reconciled so offense + defense = the net estimate.

C. Double ML with the network as controls
   Unit: team-games of his team. Treatment: his expected floor share, available x expected minutes / 48.
   Controls: the same treatment for EVERY teammate individually (who exactly was out there), the opponent's
   available talent (sum of opponents' expected share x their network value from B, refitted without the
   scored games), and the schedule.
   Partially linear model with cross-fitted ridge nuisances (5 folds x 3 repeats). Units: margin per 48.

D. Propensity weighting with the network as covariates
   P(he plays | each teammate's availability, opponent talent, schedule) by L2 logistic regression, trimmed
   to [0.05, 0.95]; Hajek inverse-probability-weighted difference in margin, scaled per 48 of his expected
   minutes. Bootstrap interval, effective-sample-size share and weighted covariate balance as diagnostics.

E. Pre-game expected minutes (guards C and D against garbage time)
   Actual minutes depend on the score (blowouts empty the bench), so C and D use minutes expected before
   tip-off: his average over the previous 10 games he played. C and D only run for rotation players (>= 15
   expected minutes) with >= 5 missed and >= 10 played games, so coach's-decision DNPs of deep-bench players
   no longer read as "absences". B needs no absences at all and covers every player.

True impact = B. C and D are noisy per-player cross-checks (~80 games each); agreement with B is the signal.
"""
from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass

import duckdb
import numpy as np
import pandas as pd
from joblib import Parallel, delayed
from scipy import sparse
from sklearn.linear_model import LogisticRegression, Ridge, RidgeCV
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import StandardScaler

from . import tracking

log = logging.getLogger(__name__)

GAME_TYPES = ("002", "004", "005")  # regular season, playoffs, play-in (no preseason, no All-Star)
PLAYER_ROW_MIN = 6.0  # player equations need enough minutes for a stable rate
PLAYER_ROW_WEIGHT = 0.5  # the ~10 player equations of a team-game share information
LAMBDAS = (1.0, 2.5, 5.0, 10.0, 20.0, 40.0, 80.0, 160.0)
ROTATION_MIN, MIN_ON, MIN_OFF = 15.0, 10, 5
MAX_MATES = 8
MIN_GAMES = 50  # the network needs enough games for cross-validation and identification
CV_FOLDS = 5
N_BOOT, DML_FOLDS, DML_REPEATS = 200, 5, 3
Z90 = 1.645
SEED = 42
SCHEDULE = ["home", "rest_days", "b2b", "playoff", "game_index"]
BOX = ["pts", "ast", "oreb", "dreb", "stl", "blk", "tov", "fga", "fta", "fg3m", "pf"]

OUTPUT_COLUMNS = {
    "player_season_key": "string", "player_id": "int64", "season": "string", "player_name": "string",
    "team_abbreviation": "string", "games_on": "int64", "games_off": "int64", "exp_min": "float64",
    "identifiable": "bool", "plus_minus_pg": "float64", "net_rating": "float64", "on_margin": "float64",
    "off_margin": "float64", "naive_on_off": "float64", "cast_value": "float64", "cast_pctl": "float64",
    "apm": "float64", "apm_se": "float64", "apm_off": "float64", "apm_def": "float64", "box_prior": "float64",
    "dml_theta": "float64", "dml_se": "float64", "dml_lo": "float64", "dml_hi": "float64",
    "psm_ate": "float64", "psm_lo": "float64", "psm_hi": "float64", "psm_matched_share": "float64",
    "smd_before": "float64", "smd_after": "float64", "overlap_min": "float64", "overlap_max": "float64",
    "true_impact": "float64", "true_impact_se": "float64",
}


# ------------------------------------------------------------------------------------------- inputs
def team_games(logs: pd.DataFrame) -> pd.DataFrame:
    """One row per team per game with margin, opponent, home flag and rest."""
    tg = (logs.groupby(["season", "game_id", "team_id"], as_index=False)
          .agg(pts=("pts", "sum"), game_date=("game_date", "first"), matchup=("matchup", "first")))
    opp = tg[["game_id", "team_id", "pts"]].rename(columns={"team_id": "opp_id", "pts": "opp_pts"})
    tg = tg.merge(opp, on="game_id")
    tg = tg[tg.team_id != tg.opp_id].copy()
    tg["margin"] = tg.pts - tg.opp_pts
    tg["home"] = tg.matchup.str.contains("vs.", regex=False).astype(int)
    tg["playoff"] = tg.game_id.str[:3].isin(["004", "005"]).astype(int)
    tg = tg.sort_values(["team_id", "game_date"])
    tg["rest_days"] = tg.groupby("team_id").game_date.diff().dt.days.fillna(3).clip(upper=4)
    tg["b2b"] = (tg.rest_days <= 1).astype(int)
    tg["game_index"] = tg.groupby(["season", "team_id"]).cumcount() / 82.0
    return tg.drop(columns=["matchup"]).reset_index(drop=True)


def expected_minutes(logs: pd.DataFrame) -> pd.DataFrame:
    """E: minutes expected before tip-off = mean of the player's previous 10 games played (season mean for his
    first game). Returns per played game `exp_min`, plus `exp_next`: the expectation for any later game."""
    g = logs.sort_values(["player_id", "game_date", "game_id"])[["player_id", "game_id", "game_date", "min"]].copy()
    by = g.groupby("player_id")["min"]
    g["exp_min"] = by.transform(lambda s: s.shift(1).rolling(10, min_periods=1).mean())
    g["exp_min"] = g.exp_min.fillna(by.transform("mean"))
    g["exp_next"] = by.transform(lambda s: s.rolling(10, min_periods=1).mean())
    return g


# ------------------------------------------------------------------------------- B: network APM
def _design(logs: pd.DataFrame, tg: pd.DataFrame, idx: dict[int, int]):
    """Sparse design for the network model: game equations + player equations. Last column = home court."""
    n = len(idx)
    rows, cols, vals, y, w, groups = [], [], [], [], [], []

    def add(entries, target, weight, group):
        r = len(y)
        for c, v in entries:
            rows.append(r), cols.append(c), vals.append(v)
        y.append(target), w.append(weight), groups.append(group)

    side = {(g, t): grp for (g, t), grp in logs.groupby(["game_id", "team_id"])}
    for row in tg.itertuples(index=False):
        if not row.home:
            continue  # one game equation per game, home perspective
        home, away = side.get((row.game_id, row.team_id)), side.get((row.game_id, row.opp_id))
        if home is None or away is None:
            continue
        ent = [(idx[p], m / 48) for p, m in zip(home.player_id, home["min"])]
        ent += [(idx[p], -m / 48) for p, m in zip(away.player_id, away["min"])]
        add(ent + [(n, 1.0)], row.margin, 1.0, row.game_id)
    for row in tg.itertuples(index=False):
        own, opp = side.get((row.game_id, row.team_id)), side.get((row.game_id, row.opp_id))
        if own is None or opp is None:
            continue
        own_min, opp_min = own["min"].to_numpy(), opp["min"].to_numpy()
        opp_ent = [(idx[p], -m / 48) for p, m in zip(opp.player_id, opp_min)]
        total = own_min.sum()
        for p, m, pm in zip(own.player_id, own_min, own.plus_minus):
            if m < PLAYER_ROW_MIN or pd.isna(pm):
                continue
            rest = total - m
            ent = [(idx[p], 1.0)]
            ent += [(idx[q], min(1.0, 4 * mq / rest)) for q, mq in zip(own.player_id, own_min) if q != p and rest > 0]
            add(ent + opp_ent + [(n, 1.0 if row.home else -1.0)], pm * 48 / m, PLAYER_ROW_WEIGHT * m / 48, row.game_id)
    X = sparse.csr_matrix((vals, (rows, cols)), shape=(len(y), n + 1))
    return X, np.asarray(y, float), np.asarray(w, float), np.asarray(groups)


def _normal_equations(X, y, w) -> tuple[np.ndarray, np.ndarray]:
    """X'WX and X'Wy: all a ridge fit needs, so one pass over the rows serves every penalty."""
    Xw = X.multiply(w[:, None]).tocsr()
    return (X.T @ Xw).toarray(), Xw.T @ y


def _solve(A: np.ndarray, c: np.ndarray, lam: float, prior: np.ndarray) -> np.ndarray:
    """argmin sum w (y - Xb)^2 + lam ||b - prior||^2 (home-court column unpenalized). Dense: ~560 unknowns,
    so this is instant."""
    pen = np.full(len(c), lam)
    pen[-1] = 1e-6
    return np.linalg.solve(A + np.diag(pen), c + pen * prior)


def _ridge(X, y, w, lam: float, prior: np.ndarray) -> np.ndarray:
    return _solve(*_normal_equations(X, y, w), lam, prior)


def _choose_lambda(X, y, w, groups, prior_from: Callable[[np.ndarray], np.ndarray]) -> float:
    """Game-grouped CV over all equations (weighted). Scoring only final margins would favour heavy shrinkage:
    a team's margin cannot tell its players apart, the player equations can.

    `prior_from(rows)` builds the prior from the given training rows. A prior learned from every game has already
    seen the games being scored, which makes shrinking toward it look better than it is."""
    err = np.zeros(len(LAMBDAS))
    for tr, te in GroupKFold(CV_FOLDS).split(X, y, groups):
        prior = prior_from(tr)
        A, c = _normal_equations(X[tr], y[tr], w[tr])
        for i, lam in enumerate(LAMBDAS):
            err[i] += float((w[te] * (y[te] - X[te] @ _solve(A, c, lam, prior)) ** 2).sum())
    return LAMBDAS[int(err.argmin())]


def box_features(logs: pd.DataFrame, players: list[int]) -> pd.DataFrame:
    tot = logs.groupby("player_id")[BOX + ["min"]].sum().reindex(players).fillna(0)
    per48 = tot[BOX].div(tot["min"].clip(lower=1), axis=0) * 48
    per48["ts"] = tot.pts / (2 * (tot.fga + 0.44 * tot.fta)).clip(lower=1)
    per48["min"] = tot["min"]
    return per48


def _box_prior(beta: np.ndarray, feats: pd.DataFrame) -> np.ndarray:
    """Second stage: regress first-pass network values on per-48 box stats (minutes-weighted), and use the
    fitted value as each player's prior mean. Low-minute players inherit what their box line implies. A player
    with no minutes in these games (possible in a training fold) has no box line, so his prior is zero."""
    seen = feats["min"].to_numpy() > 0
    X = StandardScaler().fit_transform(feats.loc[seen].drop(columns="min").to_numpy())
    prior = np.zeros(len(feats))
    prior[seen] = Ridge(alpha=1.0).fit(X, beta[seen], sample_weight=feats.loc[seen, "min"].to_numpy()).predict(X)
    return prior


def _learn_prior(X, y, w, groups, logs: pd.DataFrame, players: list[int]) -> tuple[np.ndarray, float]:
    """The box-score prior (and first-pass lambda) from these equations and the box scores of the same games."""
    zero = np.zeros(X.shape[1])
    lam0 = _choose_lambda(X, y, w, groups, lambda rows: zero)
    first = _ridge(X, y, w, lam0, zero)
    return np.append(_box_prior(first[:-1], box_features(logs, players)), 0.0), lam0


def _fit_network(X, y, w, groups, logs: pd.DataFrame, players: list[int]):
    """(coefficients, prior, lambda, first-pass lambda). The CV that picks lambda repeats the whole prior step
    inside each training fold, so nothing about a scored game reaches its own prediction."""
    def prior_from(rows):
        games = logs[logs.game_id.isin(groups[rows])]
        return _learn_prior(X[rows], y[rows], w[rows], groups[rows], games, players)[0]

    prior, lam0 = _learn_prior(X, y, w, groups, logs, players)
    lam = _choose_lambda(X, y, w, groups, prior_from)
    return _ridge(X, y, w, lam, prior), prior, lam, lam0


def network_apm(logs: pd.DataFrame, tg: pd.DataFrame, split: bool = True) -> pd.DataFrame:
    """One row per player. `split=False` skips the offense/defense split (evaluate.py only needs the net value)."""
    players = sorted(logs.player_id.unique())
    idx = {p: i for i, p in enumerate(players)}
    X, y, w, groups = _design(logs, tg, idx)
    beta, prior, lam, lam0 = _fit_network(X, y, w, groups, logs, players)
    # approximate posterior SD: sigma^2 (X'WX + lam I)^-1
    Xw = X.multiply(w[:, None]).tocsr()
    A = (X.T @ Xw).toarray() + np.diag(np.append(np.full(len(players), lam), 1e-6))
    resid = y - X @ beta
    sigma2 = float((w * resid ** 2).sum() / w.sum())
    se = np.sqrt(np.clip(np.diag(np.linalg.inv(A)) * sigma2, 0, None))
    off, deff = offense_defense(logs, tg, idx, beta[:-1], box_features(logs, players), lam) if split else (np.nan, np.nan)
    log.info("network APM: %d players, %d equations, lambda %.0f (first pass %.0f), home court %+.2f",
             len(players), len(y), lam, lam0, beta[-1])
    tracking.log_metrics({"network_lambda": lam, "network_lambda_first_pass": lam0, "home_court": beta[-1],
                          "network_players": len(players), "network_equations": len(y),
                          "network_resid_sd": np.sqrt(sigma2)})
    return pd.DataFrame({"player_id": players, "apm": beta[:-1], "apm_se": se[:-1], "box_prior": prior[:-1],
                         "apm_off": off, "apm_def": deff})


def offense_defense(logs, tg, idx, net, feats, lam) -> tuple[np.ndarray, np.ndarray]:
    """points_T - league mean = hca*home + sum_own (m/48) off_i - sum_opp (m/48) def_k, ridge toward a prior
    that splits each player's net value by his box profile, then reconciled so off + def = net."""
    n = len(idx)
    side = {(g, t): grp for (g, t), grp in logs.groupby(["game_id", "team_id"])}
    rows, cols, vals, y = [], [], [], []
    mean_pts = tg.pts.mean()
    for r, row in enumerate(tg.itertuples(index=False)):
        own, opp = side.get((row.game_id, row.team_id)), side.get((row.game_id, row.opp_id))
        if own is None or opp is None:
            continue
        r = len(y)
        for p, m in zip(own.player_id, own["min"]):
            rows.append(r), cols.append(idx[p]), vals.append(m / 48)
        for p, m in zip(opp.player_id, opp["min"]):
            rows.append(r), cols.append(n + idx[p]), vals.append(-m / 48)
        rows.append(r), cols.append(2 * n), vals.append(1.0 if row.home else -1.0)
        y.append(row.pts - mean_pts)
    X = sparse.csr_matrix((vals, (rows, cols)), shape=(len(y), 2 * n + 1))
    # prior split: offensive share of the net value from the scoring/creation box profile
    z = StandardScaler().fit_transform(feats[["pts", "ast", "ts", "fg3m"]]).sum(axis=1) - \
        StandardScaler().fit_transform(feats[["stl", "blk", "dreb"]]).sum(axis=1)
    share = 1 / (1 + np.exp(-z / 2))
    prior = np.concatenate([net * share, net * (1 - share), [0.0]])
    b = _ridge(X, np.asarray(y, float), np.ones(len(y)), lam, prior)
    off, deff = b[:n], b[n:2 * n]
    gap = net - (off + deff)
    return off + gap / 2, deff + gap / 2


# ------------------------------------------------------------------- C and D: per-player estimators
@dataclass(frozen=True)
class CrossFit:
    """One random split of the season's games into folds, with the network refitted without each fold.

    Opponent talent is a control built from network values, and those are fitted to game margins. Values from the
    full season would carry a game's own margin into the controls used to predict it."""
    fold: pd.Series  # game_id -> fold
    values: list[pd.Series]  # per fold: player_id -> network value from every other fold


def cross_fit(logs: pd.DataFrame, tg: pd.DataFrame, seed: int = SEED, n_jobs: int = 1) -> list[CrossFit]:
    """DML_REPEATS independent splits, each with DML_FOLDS network fits."""
    players = sorted(logs.player_id.unique())
    X, y, w, groups = _design(logs, tg, {p: i for i, p in enumerate(players)})
    games = np.unique(logs.game_id)
    folds = [pd.Series(np.random.default_rng(seed + r).permutation(len(games)) % DML_FOLDS, index=games)
             for r in range(DML_REPEATS)]

    def values_without(fold: pd.Series, k: int) -> pd.Series:
        rows = np.flatnonzero(fold.reindex(groups).to_numpy() != k)
        rest = logs[logs.game_id.map(fold) != k]
        beta = _fit_network(X[rows], y[rows], w[rows], groups[rows], rest, players)[0]
        return pd.Series(beta[:-1], index=players)

    fits = Parallel(n_jobs=n_jobs)(delayed(values_without)(f, k) for f in folds for k in range(DML_FOLDS))
    return [CrossFit(f, fits[r * DML_FOLDS:(r + 1) * DML_FOLDS]) for r, f in enumerate(folds)]


def opponent_talent(games: pd.DataFrame, opp: pd.DataFrame, value: pd.Series) -> np.ndarray:
    """Per game: the opponents' expected floor shares times their network values."""
    total = (opp.share * opp.player_id.map(value).fillna(0)).groupby(opp.game_id).sum()
    return games.game_id.map(total).fillna(0).to_numpy()


def _smd(x: np.ndarray, d: np.ndarray, w: np.ndarray | None = None) -> float:
    w = np.ones(len(d)) if w is None else w
    out = 0.0
    for j in range(x.shape[1]):
        t, c = x[d == 1, j], x[d == 0, j]
        pooled = np.sqrt((t.var() + c.var()) / 2)
        if pooled < 1e-9:
            continue
        diff = np.average(t, weights=w[d == 1]) - np.average(c, weights=w[d == 0])
        out = max(out, abs(diff) / pooled)
    return float(out)


def _ipw(x: np.ndarray, y: np.ndarray, d: np.ndarray) -> tuple[float, np.ndarray, np.ndarray]:
    xs = StandardScaler().fit_transform(x)
    p = LogisticRegression(alpha=2.0, max_iter=1000).fit(xs, d).predict_proba(xs)[:, 1]
    p = np.clip(p, 0.05, 0.95)
    w = np.where(d == 1, 1 / p, 1 / (1 - p))
    ate = np.average(y[d == 1], weights=w[d == 1]) - np.average(y[d == 0], weights=w[d == 0])
    return float(ate), w, p


def propensity(x: np.ndarray, y: np.ndarray, d: np.ndarray, scale: float, rng: np.random.Generator) -> dict:
    """D: inverse-probability weighting with the network (each teammate's availability) as covariates."""
    ate, w, p = _ipw(x, y, d)
    boots = []
    for _ in range(N_BOOT):
        idx = np.concatenate([rng.choice(np.flatnonzero(d == k), (d == k).sum()) for k in (0, 1)])
        boots.append(_ipw(x[idx], y[idx], d[idx])[0])
    lo, hi = np.percentile(boots, [5, 95])
    ess = sum((w[d == k].sum() ** 2) / (w[d == k] ** 2).sum() for k in (0, 1)) / len(d)
    return {"psm_ate": ate * scale, "psm_lo": lo * scale, "psm_hi": hi * scale, "psm_matched_share": ess,
            "smd_before": _smd(x, d), "smd_after": _smd(x, d, w),
            "overlap_min": float(p.min()), "overlap_max": float(p.max())}


def dml(y: np.ndarray, t: np.ndarray, repeats: list[list[tuple[np.ndarray, np.ndarray]]]) -> dict:
    """C: partially linear DML, y = theta * t + g(x) + e, ridge nuisances, cross-fitted and repeated.

    Each repeat is a list of folds (x, test): `test` marks the scored rows and `x` holds the controls for all rows,
    computed without the outcomes of the scored ones."""
    thetas, variances = [], []
    alphas = np.logspace(-1, 3, 13)
    for folds in repeats:
        y_hat, t_hat = np.zeros(len(y)), np.zeros(len(y))
        for x, te in folds:
            if not te.any():  # a short season can leave a player with no game in some fold
                continue
            tr = ~te
            sc = StandardScaler().fit(x[tr])
            y_hat[te] = RidgeCV(alphas=alphas).fit(sc.transform(x[tr]), y[tr]).predict(sc.transform(x[te]))
            t_hat[te] = RidgeCV(alphas=alphas).fit(sc.transform(x[tr]), t[tr]).predict(sc.transform(x[te]))
        u, v = y - y_hat, t - t_hat
        theta = (v * u).sum() / (v * v).sum()
        psi = (u - theta * v) * v
        thetas.append(theta)
        variances.append((psi ** 2).mean() / (v * v).mean() ** 2 / len(y))
    theta = float(np.median(thetas))
    se = float(np.sqrt(np.median(np.asarray(variances) + (np.asarray(thetas) - theta) ** 2)))
    return {"dml_theta": theta, "dml_se": se, "dml_lo": theta - Z90 * se, "dml_hi": theta + Z90 * se}


def player_frame(pid: int, logs: pd.DataFrame, tg: pd.DataFrame, exp: pd.DataFrame):
    """Team-game panel for one player on his main team: his treatment, each teammate's treatment (the
    network controls) and schedule, plus the opponents' expected share of each game."""
    mine = logs[logs.player_id == pid]
    team_id = mine.team_id.mode().iat[0]
    abbr = mine.loc[mine.team_id == team_id, "team_abbreviation"].iat[0]
    first_here = mine.loc[mine.team_id == team_id, "game_date"].min()
    earlier = mine[(mine.team_id != team_id) & (mine.game_date < first_here)]
    start = first_here if len(earlier) else pd.Timestamp.min
    later = mine[(mine.team_id != team_id) & (mine.game_date > first_here)].game_date
    end = later.min() if len(later) else pd.Timestamp.max
    games = tg[(tg.team_id == team_id) & (tg.game_date >= start) & (tg.game_date < end)].sort_values("game_date")
    games = games.reset_index(drop=True)
    team_logs = logs[(logs.team_id == team_id) & logs.game_id.isin(games.game_id)]
    roster = sorted(team_logs.player_id.unique())

    # expected share for every roster player in every game (0 when he did not play), as-of the game date
    share = pd.DataFrame(0.0, index=games.game_id, columns=roster)
    exp_any = pd.DataFrame(np.nan, index=games.game_id, columns=roster)
    for p in roster:
        e = exp[exp.player_id == p].sort_values("game_date")
        asof = pd.merge_asof(games[["game_id", "game_date"]], e[["game_date", "exp_next"]], on="game_date",
                             allow_exact_matches=False, direction="backward")
        played = e.set_index("game_id").exp_min
        val = asof.set_index("game_id").exp_next
        val = val.where(~val.index.isin(played.index), played.reindex(val.index))
        exp_any[p] = val.fillna(e.exp_min.mean() if len(e) else 0).to_numpy()
        on = games.game_id.isin(e.game_id).to_numpy()
        share[p] = np.where(on, exp_any[p].to_numpy() / 48, 0.0)

    opp_logs = logs[logs.game_id.isin(games.game_id) & (logs.team_id != team_id)]
    opp_exp = opp_logs.merge(exp[["player_id", "game_id", "exp_min"]], on=["player_id", "game_id"], how="left")
    opp = opp_exp[["game_id", "player_id"]].assign(share=opp_exp.exp_min.fillna(opp_exp["min"]) / 48)
    games["d"] = games.game_id.isin(mine.game_id).astype(int).to_numpy()
    games["t"] = share[pid].to_numpy() if pid in share else 0.0
    games["exp_min"] = exp_any[pid].to_numpy() if pid in exp_any else np.nan
    # controls: his MAX_MATES main teammates individually (deep-bench columns only add noise with ~80 games)
    mates = share.drop(columns=[pid], errors="ignore")
    mates = mates[mates.sum().nlargest(MAX_MATES).index]
    return games, mates.to_numpy(), opp, abbr, mine


def estimate_player(pid, logs, tg, exp, splits: list[CrossFit]) -> dict:
    games, mates, opp, abbr, mine = player_frame(pid, logs, tg, exp)
    on, off = games[games.d == 1], games[games.d == 0]
    row = {"player_id": pid, "team_abbreviation": abbr, "games_on": len(on), "games_off": len(off),
           "exp_min": float(games.exp_min.mean()),
           "plus_minus_pg": float(mine.plus_minus.mean()),
           "on_margin": on.margin.mean() if len(on) else np.nan,
           "off_margin": off.margin.mean() if len(off) else np.nan}
    row["naive_on_off"] = row["on_margin"] - row["off_margin"]
    row["identifiable"] = bool(len(on) >= MIN_ON and len(off) >= MIN_OFF and row["exp_min"] >= ROTATION_MIN)
    if row["identifiable"]:
        schedule = games[SCHEDULE].to_numpy(float)
        repeats, unseen = [], []  # unseen: per repeat, each game's opponent talent from the fit that left it out
        for split in splits:
            fold = games.game_id.map(split.fold).to_numpy()
            talent = np.column_stack([opponent_talent(games, opp, value) for value in split.values])
            repeats.append([(np.column_stack([mates, talent[:, k], schedule]), fold == k)
                            for k in range(len(split.values))])
            unseen.append(talent[np.arange(len(games)), fold])
        y = games.margin.to_numpy(float)
        row |= dml(y, games.t.to_numpy(float), repeats)
        scale = 48 / max(on.exp_min.mean(), 1.0)  # availability effect -> per 48 of his expected minutes
        x = np.column_stack([mates, np.mean(unseen, axis=0), schedule])
        row |= propensity(x, y, games.d.to_numpy(int), scale, np.random.default_rng(SEED + pid % 100_000))
    return row


# ------------------------------------------------------------------------------------------- season
def cast_value(logs: pd.DataFrame, apm: pd.Series) -> pd.Series:
    """Supporting cast: minutes-weighted network value of the teammates who shared games with him."""
    rows = []
    for (_, _), grp in logs.groupby(["game_id", "team_id"]):
        vals = grp.player_id.map(apm).fillna(0).to_numpy() * grp["min"].to_numpy() / 48
        total = vals.sum()
        for p, v, m in zip(grp.player_id, vals, grp["min"]):
            rows.append((p, (total - v) * m, m))
    df = pd.DataFrame(rows, columns=["player_id", "wv", "m"]).groupby("player_id").sum()
    return df.wv / df.m.clip(lower=1)


def season_impact(logs: pd.DataFrame, profiles: pd.DataFrame, n_jobs: int = -1) -> pd.DataFrame:
    logs = logs[logs.game_id.str[:3].isin(GAME_TYPES)].copy()
    tg = team_games(logs)
    if tg.game_id.nunique() < MIN_GAMES:
        log.warning("true impact: only %d games with both teams logged; skipping season", tg.game_id.nunique())
        return pd.DataFrame()
    apm = network_apm(logs, tg).set_index("player_id")
    exp = expected_minutes(logs)
    value = apm.apm
    splits = cross_fit(logs, tg, n_jobs=n_jobs)
    pids = [p for p in profiles.player_id.astype(int) if p in set(logs.player_id)]
    rows = Parallel(n_jobs=n_jobs)(delayed(estimate_player)(p, logs, tg, exp, splits) for p in pids)
    out = pd.DataFrame(rows)
    if out.empty:
        return out
    out = out.join(apm, on="player_id")
    out["cast_value"] = out.player_id.map(cast_value(logs, value))
    out["cast_pctl"] = (out.cast_value.rank(pct=True) * 100).round(1)
    # C and D measure "him vs his replacement", B measures "him vs an average player". Put C and D on B's
    # scale by removing their average offset among estimable players before combining.
    if "psm_ate" in out:
        out["psm_se"] = (out.psm_hi - out.psm_lo) / (2 * Z90)
        est = out[out.identifiable]
        for col, lo, hi in (("dml_theta", "dml_lo", "dml_hi"), ("psm_ate", "psm_lo", "psm_hi")):
            shift = float(est[col].mean() - est.apm.mean())
            out[[col, lo, hi]] = out[[col, lo, hi]] - shift
            log.info("%s: centred on the network scale (offset %+.2f)", col, shift)
            tracking.log_metrics({f"{col}_offset": shift})
    # True impact = the network estimate. C and D are per-player with ~80 games and heavy tails (SE ~8 per 48),
    # so averaging them in lets a few noisy values dominate; they are reported as independent cross-checks.
    out["true_impact"] = out.apm
    out["true_impact_se"] = out.apm_se
    tracking.log_metrics({"players": len(out), "identifiable_share": out.identifiable.mean(),
                          "true_impact_se_median": out.true_impact_se.median(),
                          "true_impact_sd": out.true_impact.std()})
    if "dml_theta" in out:
        est = out[out.identifiable]
        tracking.log_metrics({"corr_apm_dml": est.apm.corr(est.dml_theta), "corr_apm_psm": est.apm.corr(est.psm_ate)})
    return out.merge(profiles[["player_id", "player_season_key", "season", "player_name", "net_rating"]], on="player_id")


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
        if prof.empty or plogs.game_id.str[:3].isin(GAME_TYPES).sum() == 0:
            continue
        log.info("true impact %s: %d qualified players", season, len(prof))
        with tracking.child_run(f"true impact {season}", {"model": "true_impact", "season": season}):
            tracking.log_params({"seed": SEED, "lambdas": LAMBDAS, "min_games": MIN_GAMES, "max_mates": MAX_MATES,
                                 "rotation_min": ROTATION_MIN, "min_on": MIN_ON, "min_off": MIN_OFF,
                                 "n_boot": N_BOOT, "dml_folds": DML_FOLDS, "dml_repeats": DML_REPEATS,
                                 "player_row_min": PLAYER_ROW_MIN, "player_row_weight": PLAYER_ROW_WEIGHT})
            parts.append(season_impact(plogs, prof, n_jobs))
            tracking.log_frame(parts[-1], "true_impact.parquet")
    out = pd.concat([empty_frame(), *parts], ignore_index=True)
    out = out.reindex(columns=list(OUTPUT_COLUMNS)).astype(OUTPUT_COLUMNS)
    float_cols = [c for c, t in OUTPUT_COLUMNS.items() if t == "float64"]
    out[float_cols] = out[float_cols].round(3)
    con.register("_impact", out)
    con.execute("create or replace table gold.gold_player_true_impact as select * from _impact")
    con.unregister("_impact")
    return len(out)
