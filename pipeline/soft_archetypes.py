"""Soft archetypes (PyTorch): each player's style as a mix of the season's archetypes, e.g. 60% Floor General,
30% Pure Scorer, instead of the single hard K-Means label.

A small autoencoder per season. The encoder (8 standardized features -> 16 -> K) outputs mixing weights
through a softmax; the decoder is a matrix of K archetype profiles, so a player is reconstructed as a
weighted blend of archetypes:  x_hat = softmax(encoder(x)) @ Z.

Each archetype profile starts at its K-Means cluster center and keeps that cluster's name (built in
pipeline/archetypes.py), and a penalty keeps it near that center, so "Floor General" means the same thing in
the hard label and in the mix. A small entropy penalty keeps mixes readable (a few archetypes, not all 8).
MLflow logs how much better the blend reconstructs players than their hard cluster center, and how often
the top archetype of the mix agrees with the hard label.
"""
from __future__ import annotations

import logging

import duckdb
import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler

from . import tracking
from .archetypes import FEATURES

log = logging.getLogger(__name__)

HIDDEN = 16
STEPS, LR = 2000, 0.01
ENTROPY_PENALTY = 0.02  # higher = purer mixes
ANCHOR_PENALTY = 0.1  # keeps each archetype profile near its K-Means center (and so its name)
SEED = 42

MIX_COLUMNS = {"player_archetype_key": "string", "player_season_key": "string", "player_id": "int64",
               "season": "string", "cluster_id": "int64", "archetype": "string", "weight": "float64"}


def fit_mix(X: np.ndarray, centers: np.ndarray, seed: int = SEED) -> tuple[np.ndarray, np.ndarray]:
    """Train the autoencoder; return mixing weights (players x K) and archetype profiles (K x features)."""
    import torch

    torch.manual_seed(seed)
    Xt = torch.tensor(X, dtype=torch.float32)
    Z0 = torch.tensor(centers, dtype=torch.float32)
    Z = Z0.clone().requires_grad_(True)
    enc = torch.nn.Sequential(torch.nn.Linear(X.shape[1], HIDDEN), torch.nn.ReLU(), torch.nn.Linear(HIDDEN, len(centers)))
    opt = torch.optim.Adam([*enc.parameters(), Z], lr=LR)
    for _ in range(STEPS):
        opt.zero_grad()
        a = torch.softmax(enc(Xt), dim=1)
        recon = ((a @ Z - Xt) ** 2).sum(1).mean()
        entropy = -(a * torch.log(a + 1e-9)).sum(1).mean()
        loss = recon + ENTROPY_PENALTY * entropy + ANCHOR_PENALTY * ((Z - Z0) ** 2).sum()
        loss.backward()
        opt.step()
    with torch.no_grad():
        return torch.softmax(enc(Xt), dim=1).numpy().astype(float), Z.detach().numpy().astype(float)


def season_mix(df: pd.DataFrame) -> pd.DataFrame:
    """df: one season's qualified players with FEATURES, cluster_id and archetype (the hard labels)."""
    df = df.dropna(subset=FEATURES).reset_index(drop=True)
    k = int(df.cluster_id.max()) + 1
    if len(df) <= k:
        return pd.DataFrame()
    X = StandardScaler().fit_transform(df[FEATURES])
    centers = np.vstack([X[df.cluster_id.to_numpy() == c].mean(axis=0) for c in range(k)])
    names = df.groupby("cluster_id").archetype.first().reindex(range(k)).tolist()
    w, Z = fit_mix(X, centers)

    sst = float(((X - X.mean(0)) ** 2).sum())
    hard_sse = float(((X - centers[df.cluster_id.to_numpy()]) ** 2).sum())
    soft_sse = float(((X - w @ Z) ** 2).sum())
    entropy = -(w * np.log(w + 1e-9)).sum(1)
    tracking.log_params({"hidden": HIDDEN, "steps": STEPS, "lr": LR, "entropy_penalty": ENTROPY_PENALTY,
                         "anchor_penalty": ANCHOR_PENALTY, "seed": SEED, "archetypes": k})
    tracking.log_metrics({"r2_soft": 1 - soft_sse / sst, "r2_hard": 1 - hard_sse / sst,
                          "top_matches_hard_label": float((w.argmax(1) == df.cluster_id.to_numpy()).mean()),
                          "mean_top_weight": float(w.max(1).mean()),
                          "effective_archetypes": float(np.exp(entropy).mean()),
                          "profile_drift": float(np.sqrt(((Z - centers) ** 2).sum(1)).mean())})
    long = pd.DataFrame({
        "player_season_key": np.repeat(df.player_season_key.to_numpy(), k),
        "player_id": np.repeat(df.player_id.to_numpy(), k),
        "season": np.repeat(df.season.to_numpy(), k),
        "cluster_id": np.tile(np.arange(k), len(df)),
        "archetype": np.tile(np.array(names, dtype=object), len(df)),
        "weight": w.reshape(-1).round(4),
    })
    long["player_archetype_key"] = long.player_season_key + "-" + long.cluster_id.astype(str)
    return long[list(MIX_COLUMNS)]


def build_soft_archetypes(con: duckdb.DuckDBPyConnection) -> int:
    cols = ", ".join(f"p.{f}" for f in FEATURES)
    df = con.sql(f"""
        select a.player_season_key, a.player_id, a.season, a.cluster_id, a.archetype, {cols}
        from gold.gold_player_archetypes a join gold.gold_player_season_profile p using (player_season_key)
    """).df()
    parts = [pd.DataFrame({c: pd.Series(dtype=t) for c, t in MIX_COLUMNS.items()})]
    for season, g in df.groupby("season"):
        with tracking.child_run(f"soft archetypes {season}", {"model": "soft_archetypes", "season": season}):
            out = season_mix(g)
            tracking.log_frame(out, "archetype_mix.parquet")
            parts.append(out)
    mix = pd.concat(parts, ignore_index=True).astype(MIX_COLUMNS)
    con.register("_mix", mix)
    con.execute("create or replace table gold.gold_player_archetype_mix as select * from _mix")
    con.unregister("_mix")
    return mix.player_season_key.nunique()
