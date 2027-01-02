"""Data quality limits: each one on both sides of its boundary, and a held build is not published until released."""
import json

import duckdb
import pandas as pd
import pytest

from pipeline import cli, quality, sample
from pipeline import publish as pub
from pipeline.bronze import write_bronze
from pipeline.build import (
    BuildNotPublishable,
    Manifest,
    last_good_manifest,
    load_manifest,
    new_build_id,
    publishable_manifest,
    release_build,
    save_manifest,
)
from pipeline.catalog import get_catalog
from pipeline.gold import build_gold
from pipeline.silver import build_silver

SEASON = "2026-27"
# A season about a third of the way through, with every count as it should be
GOOD = {"players": 500, "advanced": 500, "no_advanced": 0, "season_minutes": 200_000, "player_games": 9_000,
        "log_minutes": 200_000, "settled_minutes": 190_000, "settled_fga": 70_000, "settled_player_games": 8_600,
        "no_plus_minus": 0, "settled_team_games": 800, "short_team_games": 0, "team_points": 114, "games": 420,
        "settled_games": 400, "one_sided_games": 0, "shots": 73_000, "settled_shots": 70_000, "qualified": 300,
        "incomplete": 0, "unrated": 0}


def found(**changes):
    return quality.season_failures(GOOD | changes)


def test_good_season_passes():
    assert found() == []


@pytest.mark.parametrize("allowed, broken, message", [
    ({"no_advanced": 5}, {"no_advanced": 6}, "6 of 500 players have no advanced stats"),
    ({"one_sided_games": 4}, {"one_sided_games": 5}, "5 of 400 games do not have exactly two teams"),
    ({"short_team_games": 8}, {"short_team_games": 9}, "9 of 800 team-games have under 235"),
    ({"no_plus_minus": 86}, {"no_plus_minus": 87}, "87 of 8,600 player-games have no plus-minus"),
    ({"incomplete": 3}, {"incomplete": 4}, "4 of 300 qualified players are missing a model input"),
    ({"unrated": 3}, {"unrated": 4}, "4 of 300 qualified players have no impact rating"),
    ({"settled_shots": 68_600}, {"settled_shots": 68_599}, "shots cover 98.0%"),
    ({"season_minutes": 180_500}, {"season_minutes": 180_499}, "season totals have 180,499 minutes"),
    ({"season_minutes": 217_200}, {"season_minutes": 217_201}, "season totals have 217,201 minutes"),
    ({"team_points": 80}, {"team_points": 79.9}, "teams average 79.9 points"),
    ({"team_points": 140}, {"team_points": 140.1}, "teams average 140.1 points"),
    ({"team_points": 60, "settled_team_games": 19}, {"team_points": 60, "settled_team_games": 20}, "average 60.0"),
])
def test_limit_boundaries(allowed, broken, message):
    assert found(**allowed) == []
    [failure] = found(**broken)
    assert message in failure and "limit" in failure


def test_one_odd_record_in_a_small_sample_is_allowed():
    assert found(settled_games=10, one_sided_games=1) == []
    assert len(found(settled_games=10, one_sided_games=2)) == 1


@pytest.mark.parametrize("table, label", [("players", "season totals"), ("advanced", "advanced stats"),
                                          ("player_games", "game logs"), ("shots", "shots")])
def test_empty_table(table, label):
    assert found(**{table: 0}) == [f"no rows for {label}"]


@pytest.mark.parametrize("key, label", quality.GROWING.items())
def test_shrinking_since_the_last_good_build(key, label):
    before = {SEASON: GOOD | {key: 10_000}}
    assert quality.failures({SEASON: GOOD | {key: 9_900}}, before) == []
    [failure] = quality.failures({SEASON: GOOD | {key: 9_899}}, before)
    assert failure.startswith(f"{SEASON}: 9,899 {label}, down from 10,000")


def test_lost_season():
    assert quality.failures({SEASON: GOOD}, {SEASON: GOOD}) == []
    assert quality.failures({SEASON: GOOD}, {SEASON: GOOD, "2025-26": GOOD}) == [
        "2025-26: the season is gone, but the last good build has it"]
    assert quality.failures({SEASON: GOOD, "2025-26": GOOD}, {SEASON: GOOD}) == []  # a new season is fine


# ------------------------------------------------------------------------ measuring real-shaped tables
@pytest.fixture(scope="module")
def season_frames():
    return sample.sample_frames()


def measured(frames, last_day=None, edit=None):
    """Measures for the invented season, as it stood on `last_day`."""
    logs, shots = (frames[k].copy() for k in ("player_game_logs", "shots"))
    for df in (logs, shots):
        df["GAME_DATE"] = pd.to_datetime(df.GAME_DATE)
    if last_day is not None:
        cut = logs.GAME_DATE.min() + pd.Timedelta(days=last_day)
        logs, shots = logs[logs.GAME_DATE <= cut], shots[shots.GAME_DATE <= cut]
    base = logs.groupby("PLAYER_ID").agg(min_total=("MIN", "sum"), gp=("MIN", "size")).reset_index()
    tables = {"player_game_logs": logs, "shots": shots, "player_season_base": base,
              "player_season_advanced": base[["PLAYER_ID"]]}
    if edit:
        edit(tables)
    con = duckdb.connect()
    con.execute("create schema silver; create schema gold")
    for name, df in tables.items():
        df = df.rename(columns=str.lower).assign(season=SEASON)
        con.register("_df", df)
        con.execute(f"create table silver.{name} as select * from _df")
    con.execute("create table gold.gold_player_season_profile as select player_id, season, "
                "gp >= 10 and min_total / gp >= 10 as is_qualified, "
                + ", ".join(f"1.0::double as {c}" for c in quality.MODEL_INPUTS) + " from silver.player_season_base")
    return quality.measure(con)


@pytest.mark.parametrize("last_day", [0, 1, 2, 3, 7, 30, None])
def test_normal_season_passes_from_opening_night_on(season_frames, last_day):
    assert quality.failures(measured(season_frames, last_day)) == []


def test_recent_games_may_lag(season_frames):
    def no_shots_yet(t):  # the shot endpoint is a day behind the game logs
        t["shots"] = t["shots"][t["shots"].GAME_DATE < t["player_game_logs"].GAME_DATE.max()]

    assert quality.failures(measured(season_frames, 7, no_shots_yet)) == []


def test_growing_season_passes_against_the_build_before(season_frames):
    assert quality.failures(measured(season_frames, 20), measured(season_frames, 10)) == []
    assert "down from" in " ".join(quality.failures(measured(season_frames, 10), measured(season_frames, 20)))


def drop(table, rows):
    def edit(t):
        t[table] = t[table][~rows(t[table])]
    return edit


def null_plus_minus(t):
    t["player_game_logs"].loc[t["player_game_logs"].PLAYER_ID % 7 == 0, "PLUS_MINUS"] = None


@pytest.mark.parametrize("edit, message", [
    (drop("shots", lambda d: d.TEAM_ID == 990_003), "shots cover"),  # one team's call came back empty
    (drop("player_game_logs", lambda d: d.TEAM_ID == 990_003), "exactly two teams"),
    (drop("player_game_logs", lambda d: d.PLAYER_ID % 12 == 0), "under 235 player-minutes"),
    (drop("player_game_logs", lambda d: d.GAME_ID < "0022500100"), "but the game logs have"),
    (drop("player_season_base", lambda d: d.PLAYER_ID % 5 == 0), "but the game logs have"),
    (drop("player_season_advanced", lambda d: d.PLAYER_ID % 12 == 0), "no advanced stats"),
    (drop("shots", lambda d: d.PLAYER_ID > 0), "no rows for shots"),
    (null_plus_minus, "no plus-minus"),
])
def test_broken_downloads_are_caught(season_frames, edit, message):
    assert message in " ".join(quality.failures(measured(season_frames, edit=edit)))


def test_missing_model_inputs_and_ratings_are_counted():
    con = duckdb.connect()
    con.execute("create schema silver; create schema gold")
    con.execute(f"create table gold.gold_player_true_impact as select '{SEASON}' as season from range(290)")
    measures = {SEASON: GOOD, "2025-26": GOOD | {"games": 49}}
    rated = quality.measure_impact(con, measures)
    assert rated[SEASON]["unrated"] == 10
    assert rated["2025-26"]["unrated"] == 0  # too few games for the model to run at all


# ------------------------------------------------------------------------------- holding and releasing
def build(settings, frames):
    for endpoint, df in frames.items():
        write_bronze(settings, endpoint, "2023-24", df)
    catalog = get_catalog(settings)
    build_silver(settings, catalog, "2023-24")
    return build_gold(settings, catalog)


@pytest.fixture
def no_database(monkeypatch):
    monkeypatch.setattr(pub, "neon_url", lambda: pytest.fail("looked up the database"))
    monkeypatch.setattr(pub, "create_engine", lambda *a, **k: pytest.fail("connected to the database"))


def test_bad_build_is_held_and_never_reaches_the_database(settings, raw_frames, monkeypatch, no_database, caplog):
    monkeypatch.setenv("NBA_MLFLOW", "0")
    good = build(settings, raw_frames)
    assert good.held_reason is None and good.quality["2023-24"]["games"] == 12

    shots = raw_frames["shots"]
    bad = build(settings, raw_frames | {"shots": shots[shots.TEAM_ID == shots.TEAM_ID.min()]})
    assert "2023-24: shots cover" in bad.held_reason and "down from" in bad.held_reason
    assert "HELD" in caplog.text
    with pytest.raises(BuildNotPublishable, match="shots cover.*release --build"):
        pub.publish(settings, catalog=None)
    monkeypatch.setattr(cli, "get_settings", lambda: settings)
    with pytest.raises(SystemExit, match="shots cover"):  # a message and a failing exit code, not a traceback
        cli.main(["publish"])
    assert last_good_manifest(settings) == good  # the next build is compared with this one, not the held one

    fixed = build(settings, raw_frames)
    assert publishable_manifest(settings) == fixed


def held(settings, reason="2026-27: no rows for shots"):
    m = Manifest(new_build_id(), "now", {}, {}, held_reason=reason)
    save_manifest(settings, m)
    return m


def test_release_lets_that_build_through_and_keeps_the_record(settings, monkeypatch):
    m = held(settings)
    monkeypatch.setattr(cli, "get_settings", lambda: settings)
    cli.main(["release", "--build", m.build_id, "--reason", " checked by hand "])
    released = publishable_manifest(settings)
    assert (released.build_id, released.held_reason) == (m.build_id, m.held_reason)
    assert released.released_reason == "checked by hand" and released.released_at
    assert last_good_manifest(settings) == released
    held(settings)  # a release does not carry over to the next build
    with pytest.raises(BuildNotPublishable, match="is held"):
        publishable_manifest(settings)


def test_release_is_refused_when_it_makes_no_sense(settings):
    old = held(settings)
    new = held(settings)
    with pytest.raises(ValueError, match="reason"):
        release_build(settings, new.build_id, "  ")
    with pytest.raises(BuildNotPublishable, match="not the latest"):
        release_build(settings, old.build_id, "x")
    with pytest.raises(BuildNotPublishable, match="no build"):
        release_build(settings, new_build_id(), "x")
    release_build(settings, new.build_id, "x")
    with pytest.raises(BuildNotPublishable, match="not held"):
        release_build(settings, new.build_id, "again")
    assert load_manifest(settings, old.build_id).blocked


@pytest.mark.parametrize("args", [["release"], ["release", "--build", "x"], ["release", "--build", "x", "--reason", " "],
                                  ["publish", "--reason", "x"], ["gold", "--build", "x"]])
def test_release_arguments_are_checked(args, monkeypatch):
    monkeypatch.setattr(cli, "get_settings", lambda: pytest.fail("started"))
    with pytest.raises(SystemExit):
        cli.main(args)


def test_manifest_from_before_the_limits_still_loads(settings):
    m = Manifest(new_build_id(), "now", {}, {})
    path = save_manifest(settings, m)
    data = json.loads(path.read_text())
    for key in ("quality", "released_reason", "released_at"):
        del data[key]
    path.write_text(json.dumps(data))
    assert publishable_manifest(settings) == m
