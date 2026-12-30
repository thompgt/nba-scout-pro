"""Held-out benchmark: it must not see the future, and it must reward a better rating."""
import numpy as np
import pandas as pd
import pytest

from pipeline import evaluate
from tests.test_impact import synthetic_league


@pytest.fixture(scope="module")
def league():
    logs, truth = synthetic_league(n_games=400)
    # team_games takes the margin from points, which are noise in this league: put the real margin into them
    margin_share = logs.groupby(["game_id", "team_id"]).plus_minus.transform("sum") / 10
    first = ~logs.duplicated(["game_id", "team_id"])
    logs["pts"] = np.where(first, 100 + margin_share, 0.0)
    return logs, truth


def cheap(truth):
    noise = pd.Series(np.random.default_rng(3).normal(size=len(truth)), index=truth.index)
    return (lambda logs, tg: {"impact": truth, "noise": noise}, evaluate.plus_minus_ratings)


def test_better_rating_scores_better(league):
    logs, truth = league
    table = evaluate.score(evaluate.calibrated_errors(evaluate.predictions(logs, cheap(truth), n_jobs=1)))
    assert table.rmse.idxmin() == "impact"
    assert table.loc["noise", "vs_current_lo"] > 0 and table.loc["home_court", "vs_current_lo"] > 0
    assert table.loc["impact", "vs_current"] == 0


def test_predictions_ignore_the_present_and_future(league):
    logs, truth = league
    raw = evaluate.predictions(logs, cheap(truth), n_jobs=1)
    start = raw[raw.block == 3].game_date.min()
    changed = logs.copy()
    later = changed.game_date >= start
    rng = np.random.default_rng(1)
    changed.loc[later, "plus_minus"] = rng.normal(0, 20, later.sum())
    changed.loc[later, "pts"] = rng.normal(12, 5, later.sum())
    again = evaluate.predictions(changed, cheap(truth), n_jobs=1)
    cols = ["home_court", "team_average", "impact", "plus_minus_per_48"]
    upto = raw.block <= 3  # block 3 itself is predicted from earlier games only
    pd.testing.assert_frame_equal(raw.loc[upto, cols], again.loc[upto, cols])
    assert not np.allclose(raw.loc[raw.block == 6, "team_average"], again.loc[raw.block == 6, "team_average"])


def test_first_game_minutes_do_not_use_the_season_mean():
    logs = pd.DataFrame({"player_id": [1, 2, 1, 2], "game_id": ["0022500001"] * 2 + ["0022500002"] * 2, "team_id": 1,
                         "game_date": pd.to_datetime(["2025-10-21"] * 2 + ["2025-10-23"] * 2), "min": [10.0, 30.0, 40.0, 5.0]})
    assert evaluate.pregame_minutes(logs).tolist() == [120.0, 120.0, 60.0, 180.0]


def test_too_few_games_is_refused(league):
    logs, truth = league
    with pytest.raises(ValueError, match="at least"):
        evaluate.predictions(logs[logs.game_id < "0022500050"], cheap(truth), n_jobs=1)
