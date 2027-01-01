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


def test_archetype_names_are_distinct_and_match_profiles():
    import numpy as np

    from pipeline.archetypes import AVERAGE_NAME, FEATURES, name_clusters

    def center(**z):
        return [z.get(f.split("_")[0], 0.0) for f in FEATURES]

    centers = np.array([
        center(ast=2.0, usg=2.0, pts=1.0),   # creator
        center(oreb=2.0, blk=2.0),           # big
        center(dreb=2.0),                    # rebounder
        center(),                            # league average
        center(ast=2.0, usg=2.0, pts=0.9),   # a second creator: still gets its own name
    ])
    names = name_clusters(centers)
    assert len(set(names)) == len(names)
    assert names[0] == "Offensive Engine"
    assert names[1] == "Rim-Running Big"
    assert names[2] == "Glass Cleaner"
    assert names[3] == AVERAGE_NAME
    # more clusters than names: extras are numbered instead of repeated
    many = name_clusters(np.random.default_rng(0).normal(size=(10, len(FEATURES))))
    assert len(set(many)) == 10


def test_weak_fit_cluster_gets_role_label_not_a_wrong_archetype():
    import numpy as np

    from pipeline.archetypes import FEATURES, name_clusters

    def center(**z):
        return [z.get(f.split("_")[0], 0.0) for f in FEATURES]

    # two big-man clusters: the clear one is a Rim-Running Big, the mild one must not borrow a guard/wing name
    names = name_clusters(np.array([center(oreb=2.0, blk=2.0, dreb=1.5), center(oreb=0.5, dreb=0.5, blk=0.5),
                                    center(dreb=2.5), center(ast=2.0, usg=2.0, pts=1.5)]))
    assert names[0] == "Rim-Running Big" and names[2] == "Glass Cleaner" and names[3] == "Offensive Engine"
    assert names[1] == "Rotation Big"


@pytest.mark.parametrize("threes, expected", [(1.0, True), (-1.5, False)])
def test_three_and_d_needs_three_point_shooting(threes, expected):
    import numpy as np

    from pipeline.archetypes import FEATURES, name_clusters

    def center(**z):
        return [z.get(f.split("_")[0], 0.0) for f in FEATURES]

    # the same efficient, low-usage ball hawks; only how many threes they take differs
    thieves = center(stl=2.0, ts=1.0, usg=-0.5, ast=-0.3, three=threes)
    assert (name_clusters(np.array([thieves, center(ast=2.0, usg=2.0, pts=1.0)]))[0] == "3-and-D Wing") == expected
    # an extreme steal rate does not make up for it, and neither does shooting for no steals
    assert name_clusters(np.array([center(stl=6.0, ts=2.0, three=-0.1)])) != ["3-and-D Wing"]
    assert name_clusters(np.array([center(stl=-0.5, ts=1.0, usg=-1.0, three=2.0)])) != ["3-and-D Wing"]


def test_every_archetype_vector_covers_every_feature():
    from pipeline.archetypes import ARCHETYPE_WEIGHTS, FEATURES, ROLE_LABELS

    assert {len(w) for w in [*ARCHETYPE_WEIGHTS.values(), *(w for _, w in ROLE_LABELS)]} == {len(FEATURES)}


def _season(n=40):
    import numpy as np

    from pipeline.archetypes import FEATURES

    df = pd.DataFrame(np.random.default_rng(0).normal(size=(n, len(FEATURES))), columns=FEATURES)
    return df.assign(player_id=range(n), season="2023-24", player_name="x",
                     player_season_key=[f"{i}-2023-24" for i in range(n)])


def test_player_without_a_shot_gets_no_archetype():
    from pipeline.archetypes import season_archetypes

    df = _season()
    df.loc[3, "three_pt_rate"] = None  # no field-goal attempts, so no rate
    out = season_archetypes(df)
    assert set(df.player_id) - set(out.player_id) == {3}
    with pytest.raises(KeyError, match="three_pt_rate"):  # a profile table from before the column existed
        season_archetypes(df.drop(columns="three_pt_rate"))


def test_model_saved_with_other_features_is_rejected():
    from sklearn.cluster import KMeans
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    from pipeline.archetypes import FEATURES

    df = _season()
    old = make_pipeline(StandardScaler(), KMeans(n_clusters=8, random_state=0)).fit(df[FEATURES[:-1]])
    with pytest.raises(ValueError, match="feature names"):
        old.predict(df[FEATURES])


@pytest.mark.parametrize("threes, expected", [(0.6, True), (0.1, False), (None, False)])
def test_legacy_app_three_and_d_needs_three_point_shooting(threes, expected):
    import numpy as np

    from ml_engine import run_clustering_pipeline

    base = ["pts_per100", "ts_pct", "ast_pct", "usg_pct", "oreb_pct", "dreb_pct", "stl_per100", "blk_per100"]
    n = 20
    df = pd.DataFrame(np.random.default_rng(0).normal(0, 0.01, (2 * n, 8)), columns=base)
    df.loc[: n - 1, ["pts_per100", "stl_per100"]] += [0.5, 5.0]  # the first half steals a lot and scores a little more
    df["three_pt_rate"] = [threes or 0.0] * n + [0.35] * n
    df = df.assign(player_id=range(2 * n), player_name="x")
    features = base if threes is None else [*base, "three_pt_rate"]
    labels = run_clustering_pipeline(df, n_clusters=2, features=features).cluster_label
    assert (labels[0] == "3-and-D Wing") == expected


def test_soft_archetypes_recover_blended_players():
    import numpy as np
    import pandas as pd

    from pipeline.archetypes import FEATURES
    from pipeline.soft_archetypes import season_mix

    rng = np.random.default_rng(0)
    a, b = np.zeros(len(FEATURES)), np.zeros(len(FEATURES))
    a[0], b[2] = 3.0, 3.0  # a scorer and a passer
    pure_a = a + rng.normal(0, 0.2, (20, len(FEATURES)))
    pure_b = b + rng.normal(0, 0.2, (20, len(FEATURES)))
    blend = 0.5 * a + 0.5 * b + rng.normal(0, 0.1, (5, len(FEATURES)))
    X = np.vstack([pure_a, pure_b, blend])
    df = pd.DataFrame(X, columns=FEATURES)
    df["cluster_id"] = [0] * 20 + [1] * 20 + [0] * 5
    df["archetype"] = df.cluster_id.map({0: "Pure Scorer", 1: "Floor General"})
    df["player_id"] = range(len(df))
    df["season"] = "2023-24"
    df["player_season_key"] = df.player_id.astype(str) + "-2023-24"
    mix = season_mix(df).pivot(index="player_id", columns="archetype", values="weight")
    assert np.allclose(mix.sum(1), 1, atol=1e-3)
    for rows, name in ((slice(0, 19), "Pure Scorer"), (slice(20, 39), "Floor General")):
        assert mix.loc[rows, name].min() > 0.5 and mix.loc[rows, name].median() > 0.85  # always the main archetype
    blended = mix.loc[40:]
    assert blended.min(axis=1).gt(0.2).all()  # in-between players get a real mix, not a forced label
