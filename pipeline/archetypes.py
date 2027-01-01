"""Player archetypes: within each season, scale features -> K-Means -> distinct names (one-to-one match to archetype profiles) -> 2D PCA map.

Runs in the pipeline (not the app) so every consumer sees the same, versioned cluster assignments.
"""
from __future__ import annotations

import duckdb
import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import silhouette_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from . import tracking

FEATURES = ["pts_per100", "ts_pct", "ast_pct", "usg_pct", "oreb_pct", "dreb_pct", "stl_per100", "blk_per100",
            "three_pt_rate"]
N_CLUSTERS = 8
SEED = 42
K_SWEEP = (4, 12)  # cluster counts scored each run as a diagnostic (MLflow metric `sweep_silhouette`)
REGISTERED_MODEL = "nba-archetypes"


# How strongly each standardized feature (FEATURES order) points to an archetype. Each cluster gets the
# archetype its center matches best, with every name used at most once, so no two clusters share a label.
#                          pts   ts   ast   usg  oreb  dreb  stl   blk  3pt
ARCHETYPE_WEIGHTS = {
    "Offensive Engine":     [0.5, 0.0, 1.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0],
    "Pure Scorer":          [1.0, 0.3, -0.5, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0],
    "Floor General":        [0.0, 0.0, 1.5, -0.5, 0.0, 0.0, 0.0, 0.0, 0.0],
    "Rim-Running Big":      [0.0, 0.5, 0.0, 0.0, 1.0, 0.0, 0.0, 1.0, -0.5],
    "Glass Cleaner":        [0.0, 0.0, 0.0, 0.0, 0.5, 1.5, 0.0, 0.0, 0.0],
    "Defensive Specialist": [-1.0, 0.0, 0.0, -0.5, 0.0, 0.0, 1.0, 0.5, 0.0],
    "3-and-D Wing":         [0.0, 0.5, -0.3, -0.5, 0.0, 0.0, 1.0, 0.0, 1.0],
}
# Features that must be above league average for the name to be given at all: weights alone would let a very high
# steal rate make up for taking no threes.
REQUIRED = {"3-and-D Wing": ["three_pt_rate", "stl_per100"]}
AVERAGE_NAME = "Rotation Piece"  # the cluster where no feature stands out above league average
AVERAGE_BONUS = 0.3
MIN_FIT = 0.15  # below this a named archetype is not given; the cluster gets a plain role-player label
# Fallback labels by what a weak-fit cluster leans toward: (name, feature weights in FEATURES order)
ROLE_LABELS = [("Rotation Big", [0, 0, 0, 0, 1, 1, 0, 1, 0]),
               ("Rotation Guard", [0, 0, 1, 0, 0, 0, 0, 0, 0]),
               ("Rotation Wing", [0.5, 0.5, 0, 0, 0, 0, 0.5, 0, 0.5])]
_UNFIT = -10.0


def _role_label(center: np.ndarray, taken: set[str]) -> str:
    leans = sorted(ROLE_LABELS, key=lambda nw: -float(center @ np.array(nw[1], float)) / sum(nw[1]))
    for name, _ in leans:
        if name not in taken:
            return name
    n = 2
    while f"{AVERAGE_NAME} {n}" in taken:
        n += 1
    return f"{AVERAGE_NAME} {n}"


def name_clusters(centers: np.ndarray) -> list[str]:
    """Distinct names for standardized cluster centers (rows in FEATURES order).

    Clusters are matched one-to-one to archetype profiles (maximizing total fit), so no two clusters share
    a name. A cluster with no good match left gets a plain role-player label instead of a misleading one.
    """
    k = len(centers)
    names = [*ARCHETYPE_WEIGHTS, AVERAGE_NAME]
    W = np.array(list(ARCHETYPE_WEIGHTS.values()))
    W = W / np.abs(W).sum(axis=1, keepdims=True)
    # A named archetype needs positive evidence; a cluster with nothing above average fits the generic name best.
    fit = np.column_stack([centers @ W.T, AVERAGE_BONUS - np.clip(centers, 0, None).mean(axis=1)])
    fit = np.where(fit < MIN_FIT, _UNFIT, fit)
    for name, needs in REQUIRED.items():
        lacking = (centers[:, [FEATURES.index(f) for f in needs]] <= 0).any(axis=1)
        fit[lacking, names.index(name)] = _UNFIT
    score = np.column_stack([fit, np.zeros((k, k))])  # one fallback slot per cluster, just under MIN_FIT
    rows, cols = linear_sum_assignment(score, maximize=True)
    out = [""] * k
    for r, c in zip(rows, cols):
        out[r] = names[c] if c < len(names) else ""
    for i in range(k):
        if not out[i]:
            out[i] = _role_label(centers[i], set(out))
    return out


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
    names = name_clusters(km.cluster_centers_)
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
