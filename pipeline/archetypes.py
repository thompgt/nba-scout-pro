"""Player archetypes: within each season, scale features -> K-Means -> rule-based names -> 2D PCA map.

Runs in the pipeline (not the app) so every consumer sees the same, versioned cluster assignments.
"""
from __future__ import annotations

import duckdb
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import silhouette_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from . import tracking

FEATURES = ["pts_per100", "ts_pct", "ast_pct", "usg_pct", "oreb_pct", "dreb_pct", "stl_per100", "blk_per100"]
N_CLUSTERS = 8
SEED = 42
K_SWEEP = (4, 12)  # cluster counts scored each run as a diagnostic (MLflow metric `sweep_silhouette`)
REGISTERED_MODEL = "nba-archetypes"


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


def k_sweep(X: np.ndarray) -> dict[int, float]:
    """Silhouette score per cluster count, logged so the choice of N_CLUSTERS can be checked each season."""
    out = {}
    for k in range(K_SWEEP[0], min(K_SWEEP[1], len(X) - 1) + 1):
        labels = KMeans(n_clusters=k, random_state=SEED, n_init=10).fit_predict(X)
        out[k] = float(silhouette_score(X, labels))
    return out


def season_archetypes(df: pd.DataFrame) -> pd.DataFrame:
    df = df.dropna(subset=FEATURES).reset_index(drop=True)
    k = min(N_CLUSTERS, len(df))
    model = Pipeline([("scale", StandardScaler()),
                      ("kmeans", KMeans(n_clusters=k, random_state=SEED, n_init=10))]).fit(df[FEATURES])
    X = model["scale"].transform(df[FEATURES])
    km = model["kmeans"]
    names = [name_cluster(c) for c in km.cluster_centers_]
    pca = PCA(n_components=2, random_state=SEED).fit(X)
    pcs = pca.transform(X)
    if 1 < k < len(df):
        tracking.log_params({"features": ",".join(FEATURES), "n_clusters": k, "seed": SEED, "n_init": 10,
                             "n_players": len(df)})
        sizes = np.bincount(km.labels_)
        tracking.log_metrics({"silhouette": silhouette_score(X, km.labels_), "inertia": km.inertia_,
                              "pca_var_pc1": pca.explained_variance_ratio_[0],
                              "pca_var_pc2": pca.explained_variance_ratio_[1],
                              "smallest_cluster": sizes.min(), "largest_cluster": sizes.max(),
                              "distinct_names": len(set(names))})
        for kk, score in k_sweep(X).items():
            tracking.log_metrics({"sweep_silhouette": score}, step=kk)
        tracking.log_sklearn(model, "model", REGISTERED_MODEL, df[FEATURES].head(5).astype(float))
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
    parts = []
    for season, g in profiles.groupby("season"):
        with tracking.child_run(f"archetypes {season}", {"model": "archetypes", "season": season}):
            parts.append(season_archetypes(g))
            tracking.log_frame(parts[-1], "archetypes.parquet")
    out = pd.concat(parts, ignore_index=True)
    con.register("_arch", out)
    con.execute("create or replace table gold.gold_player_archetypes as select * from _arch")
    con.unregister("_arch")
    return len(out)
