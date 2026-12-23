from datetime import date

import pandas as pd
import pandera.errors
import pytest

from pipeline import bronze
from pipeline.config import safe_child, validate_season
from pipeline.schemas import CONTRACTS
from pipeline.silver import clean, validate


@pytest.mark.parametrize("bad", ["2023-25", "2023/24", "23-24", "../../etc", "1990-91", "2023-24; drop"])
def test_validate_season_rejects_bad_input(bad):
    with pytest.raises(ValueError):
        validate_season(bad)


def test_safe_child_blocks_traversal(tmp_path):
    with pytest.raises(ValueError):
        safe_child(tmp_path, "..", "outside")


@pytest.mark.parametrize("d,expected", [(date(2026, 12, 22), "2026-27"), (date(2027, 3, 1), "2026-27"),
                                        (date(2026, 8, 1), "2025-26"), (date(2099, 10, 1), "2099-00")])
def test_season_for(d, expected):
    assert bronze.season_for(d) == expected


def test_ingest_recent_skips_empty_seasons(settings, monkeypatch):
    empty = {"2026-27"}  # e.g. offseason: the current season has not started
    monkeypatch.setattr(bronze, "ingest_season", lambda s, season: None if season in empty else {"ok": season})
    assert bronze.ingest_recent(settings, today=date(2026, 10, 2)) == ["2025-26", "2024-25"]


def test_ingest_recent_takes_current_season_when_it_has_data(settings, monkeypatch):
    monkeypatch.setattr(bronze, "ingest_season", lambda s, season: {"ok": season})
    assert bronze.ingest_recent(settings, today=date(2026, 12, 22)) == ["2026-27", "2025-26"]


def test_silver_contracts_accept_valid_data(raw_frames):
    for endpoint, contract in CONTRACTS.items():
        df = validate(contract, clean(contract, raw_frames[endpoint], "2023-24", "20240101T000000Z"))
        assert list(df.columns) == [c.name for c in contract.columns]


def test_silver_rejects_impossible_stats(raw_frames):
    contract = CONTRACTS["player_season_base"]
    raw = raw_frames["player_season_base"].copy()
    raw.loc[0, "FGM"] = raw.loc[0, "FGA"] + 1  # more makes than attempts
    raw.loc[1, "FG_PCT"] = 1.7  # impossible percentage
    with pytest.raises(pandera.errors.SchemaErrors):
        validate(contract, clean(contract, raw, "2023-24", "ts"))


def test_silver_clean_dedupes_repeated_rows(raw_frames):
    contract = CONTRACTS["player_season_base"]
    raw = raw_frames["player_season_base"]
    doubled = clean(contract, pd.concat([raw, raw.iloc[[0]]]), "2023-24", "ts")
    assert doubled["player_id"].is_unique


def test_missing_bronze_column_fails_loudly(raw_frames):
    contract = CONTRACTS["player_season_advanced"]
    with pytest.raises(ValueError, match="missing columns"):
        clean(contract, raw_frames["player_season_advanced"].drop(columns=["POSS"]), "2023-24", "ts")
