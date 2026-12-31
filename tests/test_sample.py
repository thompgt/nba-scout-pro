"""The sample season behind `docker compose --profile core up`."""
import numpy as np
import pytest
from conftest import migrate, run

from pipeline import sample
from pipeline.schemas import CONTRACTS
from pipeline.silver import clean, validate


@pytest.fixture(scope="module")
def frames():
    return sample.sample_frames()


def test_sample_passes_the_data_contracts(frames):
    for endpoint, contract in CONTRACTS.items():
        assert len(validate(contract, clean(contract, frames[endpoint], sample.SEASON, "now"))) == len(frames[endpoint])


def test_sample_is_consistent(frames):
    logs, shots, base = (frames[k] for k in ("player_game_logs", "shots", "player_season_base"))
    assert (len(shots), shots.SHOT_MADE_FLAG.sum()) == (logs.FGA.sum(), logs.FGM.sum())
    assert base.PTS.sum() == logs.PTS.sum()
    teams = logs.groupby("GAME_ID").TEAM_ID.nunique()
    assert (teams == 2).all()
    score = logs.groupby(["GAME_ID", "WL"]).PTS.sum().unstack()
    assert (score.W > score.L).all()
    assert base.PLAYER_NAME.is_unique
    assert np.isclose(logs.groupby(["GAME_ID", "TEAM_ID"]).MIN.sum(), 240, atol=1).all()


def test_sample_never_goes_to_a_remote_database(monkeypatch):
    monkeypatch.setenv("NEON_PIPELINE_DATABASE_URL", "postgresql://u:p@ep-x.neon.tech/db")
    monkeypatch.setattr(sample, "create_engine", lambda *a, **k: pytest.fail("connected"))
    with pytest.raises(SystemExit, match="local"):
        sample.publish_sample()


def test_sample_leaves_a_database_with_a_build_alone(db, monkeypatch):
    monkeypatch.setenv("NEON_PIPELINE_DATABASE_URL", db.url.render_as_string(hide_password=False))
    migrate()
    run(db, "insert into gold.publish_log (build_id, row_counts, gold_snapshots, silver_snapshots) "
            "values ('mine', '{}', '{}', '{}')")
    monkeypatch.setattr(sample, "publish", lambda *a: pytest.fail("published"))
    sample.publish_sample()
