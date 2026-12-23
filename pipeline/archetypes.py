"""Player archetypes: within each season, scale features -> K-Means -> rule-based names -> 2D PCA map.

Runs in the pipeline (not the app) so every consumer sees the same, versioned cluster assignments.
"""
from __future__ import annotations

import duckdb
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.preprocessing import StandardScaler

FEATURES = ["pts_per100", "ts_pct", "ast_pct", "usg_pct", "oreb_pct", "dreb_pct", "stl_per100", "blk_per100"]
N_CLUSTERS = 8
SEED = 42


def name_cluster(center: np.ndarray) -> str:
    """Heuristic names from a standardized cluster center (same order as FEATURES)."""
    pts, ts, ast, usg, oreb, dreb, stl, blk = center
    if ast > 1.0 and usg > 1.0:
        return "Offensive Engine"
    if oreb > 1.0 and blk > 1.0:
        return "Rim-Running Big"
    if ast > 0.8:
        return "Floor General"
    if stl > 0.8 and pts < 0:
        return "Defensive Specialist"
    if pts > 1.0:
        return "Pure Scorer"
    if dreb > 0.8:
        return "Glass Cleaner"
    if stl > 0.5 and pts > 0:
        return "3-and-D Wing"
    return "Rotation Piece"


def season_archetypes(df: pd.DataFrame) -> pd.DataFrame:
    df = df.dropna(subset=FEATURES).reset_index(drop=True)
    X = StandardScaler().fit_transform(df[FEATURES])
    km = KMeans(n_clusters=min(N_CLUSTERS, len(df)), random_state=SEED, n_init=10).fit(X)
    names = [name_cluster(c) for c in km.cluster_centers_]
    pcs = PCA(n_components=2, random_state=SEED).fit_transform(X)
    return pd.DataFrame({
        "player_season_key": df["player_season_key"],
        "player_id": df["player_id"],
        "season": df["season"],
        "player_name": df["player_name"],
        "cluster_id": km.labels_.astype("int64"),
        "archetype": [names[c] for c in km.labels_],
        "pc1": pcs[:, 0].round(4),
        "pc2": pcs[:, 1].round(4),
    })


def build_archetypes(con: duckdb.DuckDBPyConnection) -> int:
    profiles = con.sql("select * from gold.gold_player_season_profile where is_qualified").df()
    out = pd.concat([season_archetypes(g) for _, g in profiles.groupby("season")], ignore_index=True)
    con.register("_arch", out)
    con.execute("create or replace table gold.gold_player_archetypes as select * from _arch")
    con.unregister("_arch")
    return len(out)
