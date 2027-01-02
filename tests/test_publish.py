"""Publishing to a real Postgres: all tables change together, or none do."""
import logging
import math
import threading
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, HTTPServer

import pyarrow as pa
import pytest
from conftest import make_raw_frames, migrate, run
from psycopg2.errors import ForeignKeyViolation

from pipeline import publish as pub
from pipeline.bronze import write_bronze
from pipeline.catalog import get_catalog
from pipeline.config import Settings
from pipeline.gold import build_gold
from pipeline.silver import build_silver


@pytest.fixture(scope="module")
def build(tmp_path_factory):
    """A real gold build from synthetic data, shared by these tests (they only read it)."""
    settings = Settings(lake_root=tmp_path_factory.mktemp("lake"))
    for endpoint, df in make_raw_frames().items():
        write_bronze(settings, endpoint, "2023-24", df)
    catalog = get_catalog(settings)
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("NBA_MLFLOW", "0")
        build_silver(settings, catalog, "2023-24")
        return settings, catalog, build_gold(settings, catalog)


@pytest.fixture
def target(db, monkeypatch):
    monkeypatch.setenv("NEON_PIPELINE_DATABASE_URL", db.url.render_as_string(hide_password=False))
    monkeypatch.delenv("NBA_WEB_URL", raising=False)  # never call a real site from a test
    return db


def contents(db):
    return {t: sorted(map(repr, run(db, f"select * from gold.{t}"))) for t in [*pub.LOAD_ORDER, "publish_log"]}


def test_publish_replaces_rows_and_logs_the_build(target, build):
    settings, catalog, manifest = build
    migrate()
    counts = pub.publish(settings, catalog)
    pub.publish(settings, catalog)  # again: replaced, not duplicated
    assert counts == manifest.rows | {"gold.player": 30, "gold.team": 2}
    for name, rows in counts.items():
        assert run(target, f"select count(*) from {name}") == [(rows,)]
    log = run(target, "select build_id, row_counts, gold_snapshots, silver_snapshots, mlflow_run_id "
                      "from gold.publish_log")
    snapshots = {k: v.snapshot_id for k, v in manifest.gold.items()}
    assert log == [(manifest.build_id, counts, snapshots, manifest.silver, None)] * 2
    assert run(target, "select count(*) from gold.player_game_form where prior_games = 0 and pts_l10 is null") == [(30,)]


def test_failure_on_the_last_table_changes_nothing(target, build, monkeypatch):
    settings, catalog, _ = build
    migrate()
    pub.publish(settings, catalog)
    before = contents(target)

    good = pub.read_build

    def next_build(*args):
        tables = good(*args)
        names = pa.array(["Renamed"] * 30)
        tables["player"] = tables["player"].set_column(1, "player_name", names)
        last = pub.LOAD_ORDER[-1]
        stray = {"player_season_key": "9-2023-24", "player_id": 9, "season": "2023-24"}  # no such player
        tables[last] = pa.Table.from_pylist([stray], schema=tables[last].schema)
        return tables

    during = []
    copy = pub.copy_rows

    def spy(conn, name, *args):
        if name == pub.LOAD_ORDER[-1]:  # everything else is already replaced, but not committed
            during.append(contents(target))
        copy(conn, name, *args)

    monkeypatch.setattr(pub, "read_build", next_build)
    monkeypatch.setattr(pub, "copy_rows", spy)
    with pytest.raises(ForeignKeyViolation):
        pub.publish(settings, catalog)
    assert during == [before]  # readers were not blocked and saw the old build throughout
    assert contents(target) == before


def test_database_must_be_migrated_first(target, build):
    settings, catalog, _ = build
    migrate("0001")
    with pytest.raises(RuntimeError, match="alembic upgrade head"):
        pub.publish(settings, catalog)


def test_values_survive_the_copy(target, caplog):
    run(target, "create schema gold; create table gold.t (s text, n bigint, x double precision, ok boolean)")
    data = pa.table({
        "s": ['a "quoted", name\nJokić', "", None],
        "n": pa.array([Decimal(3), None, Decimal(0)], pa.decimal128(38, 0)),  # DuckDB sums are decimals
        "x": [1 / 3, math.nan, None],
        "ok": [True, False, None],
        "unused": [1, 2, 3],
    })
    with caplog.at_level(logging.INFO), target.begin() as conn:
        pub.copy_rows(conn, "t", data, ["s", "n", "x", "ok"])
    assert run(target, "select * from gold.t") == [
        ('a "quoted", name\nJokić', 3, 1 / 3, True), ("", None, None, False), (None, 0, None, None)]
    assert "unused" in caplog.text
    with target.begin() as conn, pytest.raises(RuntimeError, match="no missing"):
        pub.copy_rows(conn, "t", data, ["s", "missing"])


def test_player_is_named_as_in_the_latest_season():
    profile = pa.table({"player_id": [1, 1, 2], "player_name": ["New", "Old", "B"],
                        "season": ["2025-26", "2024-25", "2024-25"]})
    assert pub.latest(profile, "player_id", "player_name").sort_by("player_id").to_pylist() == [
        {"player_id": 1, "player_name": "New"}, {"player_id": 2, "player_name": "B"}]


class Web(BaseHTTPRequestHandler):
    def do_POST(self):
        self.server.seen.append((self.path, self.headers["Authorization"]))
        self.send_response(self.server.status)
        self.end_headers()

    def log_message(self, *args):
        pass


@pytest.fixture
def web(monkeypatch):
    server = HTTPServer(("127.0.0.1", 0), Web)
    server.seen, server.status = [], 200
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("NBA_WEB_URL", f"http://127.0.0.1:{server.server_port}/")
    monkeypatch.setenv("NBA_REVALIDATE_SECRET", "s3cret")
    yield server
    server.shutdown()
    server.server_close()


@pytest.mark.parametrize("status, message", [(200, "web cache cleared"), (401, "HTTP 401"), (302, "HTTP 302")])
def test_web_cache_is_cleared_with_the_secret(web, caplog, status, message):
    web.status = status
    with caplog.at_level(logging.INFO):
        pub.refresh_web()  # a failure is reported, not raised: the data is already live
    assert web.seen == [("/api/revalidate", "Bearer s3cret")]
    assert message in caplog.text and "s3cret" not in caplog.text


def test_secret_is_not_sent_over_plain_http(monkeypatch, caplog):
    monkeypatch.setenv("NBA_WEB_URL", "http://example.com")
    monkeypatch.setenv("NBA_REVALIDATE_SECRET", "s3cret")
    monkeypatch.setattr(pub.requests, "post", lambda *a, **k: pytest.fail("sent"))
    pub.refresh_web()
    assert "must be https" in caplog.text
