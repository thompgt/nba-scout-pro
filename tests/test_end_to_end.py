"""Offline end-to-end run: synthetic bronze -> silver Iceberg -> dbt gold -> gold Iceberg. No network, no Neon."""

import pandas as pd

from pipeline.archetypes import FEATURES
from pipeline.bronze import write_bronze
from pipeline.build import publishable_manifest
from pipeline.catalog import get_catalog
from pipeline.gold import GOLD_TABLES, build_gold
from pipeline.silver import build_silver


def test_bronze_to_gold_iceberg(settings, raw_frames):
    logs = raw_frames["player_game_logs"]
    first_game = logs[logs.GAME_ID == "0022300000"]
    raw_frames["player_game_logs"] = pd.concat([
        first_game.assign(GAME_ID="0012300001", GAME_DATE="2023-10-10T00:00:00"),  # preseason
        first_game.assign(GAME_ID="0032300001", GAME_DATE="2023-11-05T00:00:00"),  # All-Star
        first_game.head(1).assign(GAME_ID="0042300101", PLAYER_ID=999),  # playoff-only player, no season profile
        logs])
    for endpoint, df in raw_frames.items():
        write_bronze(settings, endpoint, "2023-24", df)
    catalog = get_catalog(settings)

    silver = build_silver(settings, catalog, "2023-24")
    assert silver["silver.player_season_base"] == 30

    # re-running a season replaces its partition instead of duplicating rows
    build_silver(settings, catalog, "2023-24")
    assert catalog.load_table("silver.player_season_base").scan().to_arrow().num_rows == 30

    manifest = build_gold(settings, catalog)
    assert publishable_manifest(settings) == manifest
    gold = manifest.rows
    assert set(gold) == {f"gold.{m.removeprefix('gold_')}" for m in GOLD_TABLES}
    assert gold["gold.player_game_form"] == 30 * 12  # the extra preseason, All-Star and unprofiled rows are left out

    form = catalog.load_table("gold.player_game_form").scan().to_pandas()
    first = form[form.prior_games == 0]
    assert set(first.game_id) == {"0022300000"}  # season openers do not carry preseason form
    assert first.pts_l10.isna().all()  # no leakage from the current game
    bins = catalog.load_table("gold.player_shot_bins").scan().to_pandas()
    assert bins.fga.sum() == len(raw_frames["shots"]) - (raw_frames["shots"].LOC_Y > 420).sum()
    assert bins.bin_x.between(0, 24).all()
    arch = catalog.load_table("gold.player_archetypes").scan().to_pandas()
    assert len(arch) == 30 and arch.archetype.notna().all()
    mix = catalog.load_table("gold.player_archetype_mix").scan().to_pandas()
    assert mix.player_archetype_key.is_unique
    assert set(mix.player_season_key) == set(arch.player_season_key)
    assert mix.groupby("player_season_key").weight.sum().round(3).eq(1).all()  # a mix sums to 100%
    names = arch.groupby("cluster_id").archetype.first()
    assert (mix.archetype == mix.cluster_id.map(names)).all()  # same names as the hard labels
    pct = catalog.load_table("gold.player_season_percentiles").scan().to_pandas()
    assert pct.filter(like="_pctl").stack().between(0, 100).all()


def test_gold_run_is_tracked_in_mlflow(settings, raw_frames, monkeypatch):
    import mlflow

    monkeypatch.delenv("MLFLOW_TRACKING_URI", raising=False)
    monkeypatch.setenv("NBA_MLFLOW", "1")
    for endpoint, df in raw_frames.items():
        write_bronze(settings, endpoint, "2023-24", df)
    catalog = get_catalog(settings)
    build_silver(settings, catalog, "2023-24")
    manifest = build_gold(settings, catalog)

    assert (settings.lake_root / "mlflow.db").exists()  # local store inside the lake, nothing global
    runs = mlflow.search_runs(experiment_names=["nba-scout-gold"], output_format="list")
    parent = next(r for r in runs if r.info.run_name == "gold")
    assert (parent.info.run_id, parent.data.tags["build_id"]) == (manifest.mlflow_run_id, manifest.build_id)
    assert parent.data.tags["snapshot.silver.player_season_base"].isdigit()
    arch = next(r for r in runs if r.data.tags.get("model") == "archetypes")
    assert arch.data.tags["season"] == "2023-24"
    assert -1 <= arch.data.metrics["silhouette"] <= 1
    assert arch.data.params["n_clusters"] == "8"
    sweep = mlflow.MlflowClient().get_metric_history(arch.info.run_id, "sweep_silhouette")
    assert [m.step for m in sweep] == list(range(4, 13))
    assert mlflow.MlflowClient().search_model_versions("name = 'nba-archetypes'")
    signature = mlflow.models.get_model_info("models:/nba-archetypes/1").signature
    assert signature.inputs.input_names() == arch.data.params["features"].split(",") == FEATURES


def test_tracking_can_be_disabled(settings, raw_frames, monkeypatch):
    monkeypatch.setenv("NBA_MLFLOW", "0")
    for endpoint, df in raw_frames.items():
        write_bronze(settings, endpoint, "2023-24", df)
    catalog = get_catalog(settings)
    build_silver(settings, catalog, "2023-24")
    assert build_gold(settings, catalog).mlflow_run_id is None
    assert not (settings.lake_root / "mlflow.db").exists()
