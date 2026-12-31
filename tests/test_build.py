from datetime import UTC, datetime

import pyarrow as pa
import pytest

from pipeline import publish as pub
from pipeline.build import (
    BuildNotPublishable,
    Manifest,
    TableVersion,
    load_manifest,
    new_build_id,
    publishable_manifest,
    save_manifest,
)
from pipeline.catalog import get_catalog, snapshot_id, write_table

TABLE = "gold.player_season_profile"


def manifest(day=1, held_reason=None, **gold):
    now = datetime(2026, 12, day, tzinfo=UTC)
    return Manifest(new_build_id(now), now.isoformat(), gold, {"silver.shots": 2**62 + 1}, "run", held_reason)


def test_manifest_round_trip(settings):
    m = manifest(gold=TableVersion(2**62 + 1, 3))
    save_manifest(settings, m)
    assert load_manifest(settings, m.build_id) == m


@pytest.mark.parametrize("bad", ["../../secrets", "latest", ""])
def test_build_id_is_validated(settings, bad):
    with pytest.raises(ValueError):
        load_manifest(settings, bad)


def test_latest_build_is_published(settings):
    old, new = manifest(day=1), manifest(day=2)
    save_manifest(settings, new)
    save_manifest(settings, old)
    assert publishable_manifest(settings) == new


def test_nothing_to_publish_without_a_build(settings):
    with pytest.raises(BuildNotPublishable, match="pipeline gold"):
        publishable_manifest(settings)


def test_held_build_is_refused_before_connecting(settings, monkeypatch):
    save_manifest(settings, manifest(day=1))
    save_manifest(settings, manifest(day=2, held_reason="silhouette below limit"))
    monkeypatch.setattr(pub, "create_engine", lambda *a, **k: pytest.fail("connected to the database"))
    with pytest.raises(BuildNotPublishable, match="silhouette"):
        pub.publish(settings, catalog=None)


def test_publish_reads_the_builds_own_snapshot(settings):
    catalog = get_catalog(settings)
    table = write_table(catalog, TABLE, pa.table({"x": [1, 2, 3]}))
    m = manifest(**{TABLE: TableVersion(snapshot_id(table), 3)})
    write_table(catalog, TABLE, pa.table({"x": [9]}))  # a later build that failed before its manifest
    assert sorted(pub.read_table(catalog, m, TABLE)["x"].to_pylist()) == [1, 2, 3]


def test_row_count_must_match_the_manifest(settings):
    catalog = get_catalog(settings)
    table = write_table(catalog, TABLE, pa.table({"x": [1, 2, 3]}))
    with pytest.raises(RuntimeError, match="read 3 rows"):
        pub.read_table(catalog, manifest(**{TABLE: TableVersion(snapshot_id(table), 4)}), TABLE)
    with pytest.raises(RuntimeError, match="has no"):
        pub.read_table(catalog, manifest(), TABLE)


def test_empty_table_can_be_published(settings):
    catalog = get_catalog(settings)
    write_table(catalog, TABLE, pa.table({"x": [1]}))
    table = write_table(catalog, TABLE, pa.table({"x": pa.array([], pa.int64())}))
    assert pub.read_table(catalog, manifest(**{TABLE: TableVersion(snapshot_id(table), 0)}), TABLE).num_rows == 0
