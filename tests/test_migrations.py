"""Migrations against a real Postgres. Skipped unless TEST_POSTGRES_URL points at a local server, for example:

    docker run -d --name nba-test-pg -e POSTGRES_PASSWORD=local -p 127.0.0.1:55440:5432 postgres:17-alpine
    TEST_POSTGRES_URL="postgresql://postgres:local@127.0.0.1:55440/postgres?sslmode=disable"

Each test gets its own database, dropped afterwards.
"""
import os
import re
import secrets

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from pipeline.config import REPO_ROOT
from pipeline.db import LOCAL_HOSTS, postgres_url
from pipeline.gold import GOLD_TABLES

pytestmark = pytest.mark.skipif(not os.getenv("TEST_POSTGRES_URL"), reason="needs TEST_POSTGRES_URL (local Postgres)")

KEY = "1-2025-26"
SEED = f"""
    insert into gold.player values (1, 'A Player');
    insert into gold.team values (10, 'ATL');
    insert into gold.player_season_profile (player_season_key, player_id, season, player_name, team_id, is_qualified)
        values ('{KEY}', 1, '2025-26', 'A Player', 10, true);
"""


@pytest.fixture
def server():
    url = postgres_url("TEST_POSTGRES_URL")
    assert url.host in LOCAL_HOSTS, "tests only run against a local Postgres"
    engine = create_engine(url, isolation_level="AUTOCOMMIT")
    with engine.connect() as conn:
        yield conn, url
    engine.dispose()


@pytest.fixture
def db(server, monkeypatch):
    conn, url = server
    name = f"nba_test_{secrets.token_hex(4)}"
    conn.execute(text(f"create database {name}"))
    url = url.set(database=name)
    monkeypatch.setenv("NBA_MIGRATION_DATABASE_URL", url.render_as_string(hide_password=False))
    engine = create_engine(url)
    yield engine
    engine.dispose()
    conn.execute(text(f"drop database {name} with (force)"))


def migrate(revision="head"):
    command.upgrade(Config(REPO_ROOT / "alembic.ini"), revision)


def run(engine, sql):
    with engine.begin() as conn:
        result = conn.execute(text(sql))
        return result.fetchall() if result.returns_rows else None


def test_empty_database_is_built_from_scratch(db):
    migrate()
    migrate()  # nothing left to do
    tables = {r[0] for r in run(db, "select table_name from information_schema.tables where table_schema = 'gold'")}
    assert tables == {m.removeprefix("gold_") for m in GOLD_TABLES} | {"player", "team"}


def test_existing_tables_are_converted_with_their_rows(db):
    migrate("0001")  # the state the old publish left behind
    run(db, f"""
        insert into gold.player_season_profile
            (player_season_key, player_id, season, player_name, team_id, team_abbreviation, is_qualified)
            values ('1-2024-25', 1, '2024-25', 'Old Name', 10, 'ATL', true),
                   ('{KEY}', 1, '2025-26', 'New Name', 10, 'ATL', true);
        insert into gold.player_shot_bins values ('b', 1, '2025-26', 0, 0, 5, '3');
        insert into gold.player_game_form (player_game_key, player_id, season)
            values ('1-g', 1, '2025-26'), ('2-g', 2, '2025-26');
    """)
    migrate()
    assert run(db, "select fga - fgm from gold.player_shot_bins") == [(2,)]  # numbers now, not text
    assert run(db, "select player_season_key from gold.player_game_form") == [(KEY,)]  # the unlinked row is gone
    assert run(db, "select * from gold.player") == [(1, "New Name")]
    assert run(db, "select count(*) from gold.player_season_profile") == [(2,)]


@pytest.mark.parametrize("bad", [
    "insert into gold.player_shot_bins values ('b', 2, '2025-26', 0, 0, 5, 3)",  # no such player-season
    "insert into gold.player_shot_bins values ('b', 1, '2025-26', 0, 0, 5, 6)",  # more makes than attempts
    f"insert into gold.player_season_percentiles (player_season_key, player_id, season, ts_pct_pctl) "
    f"values ('{KEY}', 1, '2025-26', 101)",
    "insert into gold.player_season_percentiles (player_season_key, player_id, season) "
    "values ('9-2025-26', 1, '2025-26')",  # key disagrees with player_id
    f"insert into gold.player_archetype_mix values ('m', '{KEY}', 1, '2025-26', 0, 'Big', 1.2)",
    "delete from gold.player where player_id = 1",  # still has a season
    "update gold.player_season_profile set season = '2025'",
])
def test_bad_rows_are_rejected(db, bad):
    migrate()
    run(db, SEED)
    with pytest.raises(IntegrityError):
        run(db, bad)


def test_missing_percentiles_are_allowed(db):
    migrate()
    run(db, SEED)
    run(db, f"insert into gold.player_season_percentiles (player_season_key, player_id, season) "
            f"values ('{KEY}', 1, '2025-26')")


def test_roles_have_least_privilege(db, server):
    """Runs sql/neon_roles.sql with renamed roles, because roles belong to the whole server."""
    prefix = f"t{secrets.token_hex(4)}"
    sql = re.sub(r"\bnba_(pipeline|app|api)\b", rf"{prefix}_\1", (REPO_ROOT / "sql/neon_roles.sql").read_text("utf-8"))
    migrate()
    try:
        run(db, sql)
        run(db, "create table app.note (id int)")  # a table added by a later migration
        run(db, "create table gold.extra (id int)")

        def allowed(role, statement):
            try:
                with db.begin() as conn:
                    conn.execute(text(f"set local role {prefix}_{role}"))
                    conn.execute(text(statement))
                return True
            except DBAPIError as e:
                assert "permission denied" in str(e) or "must be owner" in str(e), e
                return False

        read, write = "select * from gold.extra", "insert into gold.extra values (1)"
        note, ddl = "insert into app.note values (1)", "create table gold.x (id int)"
        got = {r: [allowed(r, s) for s in (read, write, note, ddl, "drop table gold.team")]
               for r in ("pipeline", "app", "api")}
        assert got == {"pipeline": [True, True, False, False, False],
                       "app": [True, False, False, False, False],
                       "api": [True, False, True, False, False]}
    finally:
        for r in ("pipeline", "app", "api"):
            run(db, f"drop owned by {prefix}_{r}; drop role {prefix}_{r}")
