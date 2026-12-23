"""True Impact estimators: both should recover a planted effect that naive on/off gets wrong."""
import numpy as np
import pandas as pd

from pipeline.impact import dml, psm, team_games


def confounded_games(n=240, effect=6.0, seed=0):
    """The star sits more often when the cast is strong (rest games), so naive on/off understates him."""
    rng = np.random.default_rng(seed)
    cast = rng.normal(0, 1, n)
    opp = rng.normal(0, 1, n)
    home = rng.integers(0, 2, n)
    p_play = 1 / (1 + np.exp(-(1.2 - 1.3 * cast)))
    d = (rng.random(n) < p_play).astype(int)
    y = effect * d + 5 * cast - 3 * opp + 2 * home + rng.normal(0, 4, n)
    x = np.column_stack([cast, opp, home])
    return x, y, d


def test_naive_is_biased_but_both_methods_recover_effect():
    x, y, d = confounded_games()
    naive = y[d == 1].mean() - y[d == 0].mean()
    assert naive < 3.5  # confounding hides most of the +6

    p = psm(x, y, d, np.random.default_rng(1))
    assert abs(p["psm_ate"] - 6) < 2.5
    assert p["psm_lo"] < p["psm_ate"] < p["psm_hi"]
    assert p["smd_after"] < p["smd_before"]

    m = dml(x, y, d, seed=1)
    assert abs(m["dml_theta"] - 6) < 2.5
    assert m["dml_se"] > 0 and m["dml_lo"] < m["dml_theta"] < m["dml_hi"]


def test_team_games_margin_and_leave_one_out_opponent_strength():
    rows = []
    # team 1 beats team 2 by 10 then loses by 4; team 2 plays team 3 once and wins by 6
    for gid, date, (t1, p1), (t2, p2) in [
        ("0022500001", "2025-10-21", (1, 110), (2, 100)),
        ("0022500002", "2025-10-23", (2, 104), (1, 100)),
        ("0022500003", "2025-10-24", (2, 96), (3, 90)),
    ]:
        rows += [
            {"season": "2025-26", "game_id": gid, "team_id": t1, "pts": p1, "game_date": pd.Timestamp(date), "matchup": "A vs. B"},
            {"season": "2025-26", "game_id": gid, "team_id": t2, "pts": p2, "game_date": pd.Timestamp(date), "matchup": "B @ A"},
        ]
    tg = team_games(pd.DataFrame(rows)).set_index(["game_id", "team_id"])
    assert tg.loc[("0022500001", 1), "margin"] == 10
    assert tg.loc[("0022500001", 1), "home"] == 1
    # team 2's other games: +4 and +6 -> opponent strength for team 1 in game 1 is +5
    assert tg.loc[("0022500001", 1), "opp_strength"] == 5
    assert tg.loc[("0022500002", 1), "b2b"] == 0 and tg.loc[("0022500003", 2), "b2b"] == 1
