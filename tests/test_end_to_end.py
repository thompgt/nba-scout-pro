"""Offline end-to-end run: synthetic bronze -> silver Iceberg -> dbt gold -> gold Iceberg. No network, no Neon."""

from pipeline.bronze import write_bronze
from pipeline.catalog import get_catalog
from pipeline.gold import GOLD_TABLES, build_gold
from pipeline.silver import build_silver



def test_bronze_to_gold_iceberg(settings, raw_frames):
    for endpoint, df in raw_frames.items():
        write_bronze(settings, endpoint, "2023-24", df)
    catalog = get_catalog(settings)

    silver = build_silver(settings, catalog, "2023-24")
    assert silver["silver.player_season_base"] == 30

    # re-running a season replaces its partition instead of duplicating rows
    build_silver(settings, catalog, "2023-24")
    assert catalog.load_table("silver.player_season_base").scan().to_arrow().num_rows == 30

    gold = build_gold(settings, catalog)
    assert set(gold) == {f"gold.{m.removeprefix('gold_')}" for m in GOLD_TABLES}
    assert gold["gold.player_game_form"] == 30 * 12

    form = catalog.load_table("gold.player_game_form").scan().to_pandas()
    first = form[form.prior_games == 0]
    assert first.pts_l10.isna().all()  # no leakage from the current game
    bins = catalog.load_table("gold.player_shot_bins").scan().to_pandas()
    assert bins.fga.sum() == 600 - (raw_frames["shots"].LOC_Y > 420).sum()
    assert bins.bin_x.between(0, 24).all()
    arch = catalog.load_table("gold.player_archetypes").scan().to_pandas()
    assert len(arch) == 30 and arch.archetype.notna().all()
    pct = catalog.load_table("gold.player_season_percentiles").scan().to_pandas()
    assert pct.filter(like="_pctl").stack().between(0, 100).all()
