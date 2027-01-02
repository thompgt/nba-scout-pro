"""True Impact: the network model credits players, not their teammates; the causal cross-checks recover a
planted effect that naive on/off misses."""
import numpy as np
import pandas as pd
from sklearn.model_selection import GroupKFold

from pipeline import impact
from pipeline.impact import dml, expected_minutes, network_apm, propensity, team_games


def synthetic_league(n_teams=10, roster=9, n_games=400, seed=0):
    """Players with known values. Team 0 has one star surrounded by a weak cast; team 1 has a mediocre role
    player surrounded by stars (the case plus-minus gets wrong). Lineups overlap at random, as the model
    assumes, and game margins / player plus-minus are simulated from the true values."""
    rng = np.random.default_rng(seed)
    value = rng.normal(0, 2, (n_teams, roster))
    value[0] = [8, -3, -3, -3, -3, -2, -2, -2, -2]  # star, weak cast
    value[1] = [0, 6, 6, 5, 5, 4, 2, 2, 2]  # role player among stars
    pid = 1000 + np.arange(n_teams * roster).reshape(n_teams, roster)
    minutes = np.array([34, 32, 30, 28, 26, 24, 22, 20, 24], float)
    rows, start = [], pd.Timestamp("2025-10-21")
    for g in range(n_games):
        h, a = rng.choice(n_teams, 2, replace=False)
        gid = f"00225{g:05d}"
        date = start + pd.Timedelta(days=g // 5)
        strength = {t: (minutes / 48 * value[t]).sum() for t in (h, a)}
        margin = strength[h] - strength[a] + 2 + rng.normal(0, 8)
        for t, o, home in ((h, a, True), (a, h, False)):
            m = minutes * rng.uniform(0.85, 1.15, roster)
            m *= 240 / m.sum()
            team_margin = margin if home else -margin
            for i in range(roster):
                own_on = value[t, i] + sum(min(1, 4 * m[j] / (m.sum() - m[i])) * value[t, j] for j in range(roster) if j != i)
                rate = own_on - (m / 48 * value[o]).sum() + (2 if home else -2)
                pm = m[i] / 48 * rate + rng.normal(0, 3) + 0.3 * (team_margin - (strength[t] - strength[o]))
                rows.append({"season": "2025-26", "game_id": gid, "game_date": date, "team_id": t + 1,
                             "team_abbreviation": f"T{t}", "matchup": f"T{t} vs. T{o}" if home else f"T{t} @ T{o}",
                             "player_id": int(pid[t, i]), "min": float(m[i]), "plus_minus": float(pm),
                             # box stats are uninformative noise here, so the prior cannot do the work
                             **{c: int(rng.integers(0, 12)) for c in ["pts", "ast", "oreb", "dreb", "stl", "blk", "tov", "fga", "fta", "fg3m", "pf"]}})
    logs = pd.DataFrame(rows)
    return logs, pd.Series(value.ravel(), index=pid.ravel())


def test_network_apm_credits_players_not_teammates():
    logs, truth = synthetic_league()
    apm = network_apm(logs, team_games(logs)).set_index("player_id").apm
    assert np.corrcoef(apm.reindex(truth.index), truth)[0, 1] > 0.7
    star, role = 1000, 1009
    raw = logs.groupby("player_id").plus_minus.mean()
    assert raw[role] > raw[star]  # plus-minus is fooled by the supporting casts
    assert apm[star] > apm[role]  # the network model is not (estimates are shrunk, so compare ranks)


def altered(logs, games):
    """The same season with different results in `games`."""
    out, rng = logs.copy(), np.random.default_rng(9)
    hit = out.game_id.isin(games)
    out.loc[hit, ["plus_minus", "pts"]] = rng.normal(0, 30, (hit.sum(), 2)).round()
    return out


def test_lambda_cv_never_scores_a_game_with_a_prior_that_has_seen_it(monkeypatch):
    """Changing the results of one fold's games must leave the prior used to score that fold as it was."""
    logs, _ = synthetic_league(n_games=60)
    logs["pts"] = logs.pts.astype(float)
    learned = []
    box_prior = impact._box_prior
    monkeypatch.setattr(impact, "_box_prior", lambda *a: learned.append(box_prior(*a)) or learned[-1])

    def priors(data):
        learned.clear()
        network_apm(data, team_games(data), split=False)
        return list(learned)

    tg = team_games(logs)
    X, y, _, groups = impact._design(logs, tg, {p: i for i, p in enumerate(sorted(logs.player_id.unique()))})
    before = priors(logs)
    for _, scored in GroupKFold(5).split(X, y, groups):
        after = priors(altered(logs, groups[scored]))
        assert sum(np.allclose(a, b) for a, b in zip(before, after, strict=True)) == 1


def test_player_unseen_in_a_training_fold_gets_a_zero_prior():
    logs, _ = synthetic_league(n_games=60)
    players = [1, *sorted(logs.player_id.unique())]  # player 1 has no games
    prior = impact._box_prior(np.ones(len(players)), impact.box_features(logs, players))
    assert prior[0] == 0 and np.allclose(prior[1:], 1)


def test_double_ml_scores_no_game_with_controls_that_have_seen_it(monkeypatch):
    """Opponent talent comes from network values, which are fitted to margins. Changing one game's result must leave
    the controls of the fold that scores it as they were."""
    logs, _ = synthetic_league(n_games=100)
    logs["pts"] = logs.pts.astype(float)
    player = 1000
    his = logs[logs.player_id == player].game_id.tolist()
    logs = logs[~((logs.player_id == player) & logs.game_id.isin(his[2::3]))].reset_index(drop=True)  # some absences
    profile = pd.DataFrame({"player_id": [player], "player_season_key": "k", "season": "2025-26", "player_name": "x",
                            "net_rating": 0.0})
    scored = []

    class Spy(impact.RidgeCV):
        def predict(self, X):
            scored.append(X.copy())
            return super().predict(X)

    monkeypatch.setattr(impact, "RidgeCV", Spy)

    def controls(data):
        scored.clear()
        assert impact.season_impact(data, profile, n_jobs=1).identifiable.all()
        return list(scored)

    before, after = controls(logs), controls(altered(logs, [his[0]]))
    same = [np.allclose(a, b) for a, b in zip(before, after, strict=True)]
    assert sum(same) == 2 * impact.DML_REPEATS  # margin and treatment, once per repeat


def confounded(n=240, effect=6.0, seed=0):
    """Availability depends on which teammates are available: naive on/off is biased."""
    rng = np.random.default_rng(seed)
    mates = rng.integers(0, 2, (n, 4)).astype(float)
    opp = rng.normal(0, 1, n)
    p = 1 / (1 + np.exp(-(1.5 - 1.6 * mates[:, 0] - 1.2 * mates[:, 1])))
    d = (rng.random(n) < p).astype(int)
    y = effect * d + 6 * mates[:, 0] + 4 * mates[:, 1] - 3 * opp + rng.normal(0, 4, n)
    return np.column_stack([mates, opp]), y, d


def test_causal_cross_checks_recover_effect():
    x, y, d = confounded()
    naive = y[d == 1].mean() - y[d == 0].mean()
    assert naive < 3.5
    ipw = propensity(x, y, d, scale=1.0, rng=np.random.default_rng(1))
    assert abs(ipw["psm_ate"] - 6) < 2.5 and ipw["psm_lo"] < ipw["psm_ate"] < ipw["psm_hi"]
    assert ipw["smd_after"] < ipw["smd_before"]
    fold = np.random.default_rng(1).permutation(len(y)) % 5
    m = dml(y, d.astype(float), [[(x, fold == k) for k in range(5)]])
    assert abs(m["dml_theta"] - 6) < 2.5 and m["dml_se"] > 0


def test_expected_minutes_use_only_prior_games():
    logs = pd.DataFrame({"player_id": 1, "game_id": [f"002250000{i}" for i in range(4)],
                         "game_date": pd.date_range("2025-10-21", periods=4), "min": [10.0, 20.0, 30.0, 40.0]})
    e = expected_minutes(logs).set_index("game_id")
    assert e.exp_min.tolist() == [25.0, 10.0, 15.0, 20.0]  # first game falls back to the season mean
    assert e.exp_next.iloc[-1] == 25.0
