import pandas as pd
import pytest

from pipeline import cli, pbp
from pipeline.bronze import write_bronze

SEASON = "2023-24"


def game(gid="0022300001", last_period=4, ended=True, home="101", away="99"):
    rows = [{"gameId": gid, "actionNumber": p, "clock": "PT00M00.00S", "period": p, "actionType": "period",
             "subType": "end", "scoreHome": home, "scoreAway": away} for p in range(1, last_period + 1)]
    if not ended:
        rows[-1] |= {"actionType": "Made Shot", "subType": "Jump Shot"}
    return pd.DataFrame(rows)


@pytest.fixture
def calls(monkeypatch):
    seen = []
    monkeypatch.setattr(pbp.time, "sleep", lambda s: None)
    monkeypatch.setattr(pbp, "fetch_game", lambda gid: seen.append(gid) or game(gid))
    return seen


@pytest.mark.parametrize("df,expected", [
    (game(), True),
    (game(last_period=5), True),
    (game(ended=False), False),  # 4th quarter in progress
    (game(last_period=3), False),
    (game(home="99", away="99"), False),  # tied after regulation: overtime to come
    (pd.DataFrame(columns=pbp.KEEP), False),
])
def test_is_finished(df, expected):
    assert pbp.is_finished(df) is expected


def test_ingest_resumes_and_skips_other_game_types(settings, calls):
    ids = ["0022300002", "0022300001", "0042300101", "0012300001", "0032300001"]  # last two: preseason, All-Star
    assert pbp.ingest_pbp(settings, SEASON, ids, limit=1) == 1
    assert pbp.ingest_pbp(settings, SEASON, ids) == 2
    assert calls == ["0022300001", "0022300002", "0042300101"]  # nothing fetched twice
    assert pbp.load_pbp(settings, SEASON).gameId.nunique() == 3


def test_unfinished_game_is_not_stored(settings, calls, monkeypatch):
    monkeypatch.setattr(pbp, "fetch_game", lambda gid: game(gid, ended=False))
    assert pbp.ingest_pbp(settings, SEASON, ["0022300001"]) == 0
    assert pbp.load_pbp(settings, SEASON).empty  # so a later run fetches it again


def test_one_failing_game_does_not_stop_the_run(settings, calls, monkeypatch):
    def fetch(gid):
        if gid == "0022300001":
            raise ConnectionError
        return game(gid)

    monkeypatch.setattr(pbp, "fetch_game", fetch)
    assert pbp.ingest_pbp(settings, SEASON, ["0022300001", "0022300002"]) == 1


def test_fetch_game_rejects_bad_id():
    with pytest.raises(ValueError):
        pbp.fetch_game("../../etc")


def test_cli_reads_game_ids_from_bronze(settings, raw_frames, calls, monkeypatch):
    write_bronze(settings, "player_game_logs", SEASON, raw_frames["player_game_logs"])
    monkeypatch.setattr(cli, "get_settings", lambda: settings)
    cli.main(["pbp", "--season", SEASON, "--limit", "2"])
    assert calls == ["0022300000", "0022300001"]


@pytest.mark.parametrize("argv", [["pbp"], ["gold", "--limit", "5"], ["pbp", "--season", SEASON, "--limit", "0"]])
def test_cli_rejects_bad_arguments(argv):
    with pytest.raises(SystemExit):
        cli.main(argv)
