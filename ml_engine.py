import pandas as pd
import numpy as np
from scipy import stats
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler
from sklearn.decomposition import PCA

def calculate_percentiles(df):
    """Transforms raw stats into league-wide percentiles (0-100)."""
    # Metrics to percentile-ize
    # Note: user asked for Scoring Volume (PTS/75 or Per 36). We'll assume PTS/GP or normalized in df.
    # The df from database.py has PTS, REB, AST, etc.
    # Let's calculate Per 36 for PTS if possible, or just use raw for now as placeholder if normalizing is complex.
    # We will use the 8 metrics specified: PTS, TS%, AST%, USG%, OREB%, DREB%, STL%, and BLK%.
    
    metrics = {
        'pts': 'Scoring Volume',
        'ts_pct': 'TS%',
        'ast_pct': 'AST%',
        'usg_pct': 'USG%',
        'oreb_pct': 'OREB%',
        'dreb_pct': 'DREB%',
        'stl_pct': 'STL%',
        'blk_pct': 'BLK%'
    }
    
    pct_df = df[['player_id', 'player_name']].copy()
    
    for col, label in metrics.items():
        # Calculate percentile of score for each player
        pct_df[label] = df[col].apply(lambda x: stats.percentileofscore(df[col], x))
    
    return pct_df

DEFAULT_FEATURES = ['pts', 'ts_pct', 'ast_pct', 'usg_pct', 'oreb_pct', 'dreb_pct', 'stl_pct', 'blk_pct']

def run_clustering_pipeline(df, n_clusters=8, features=DEFAULT_FEATURES):
    """Applies scaling, K-Means clustering, and PCA for visualization.

    `features` must keep the order pts, ts, ast, usg, oreb, dreb, stl, blk: the archetype rules below index by position.
    "3-and-D Wing" also needs `three_pt_rate` in `features`; without it nobody gets that label.
    """
    X = df[list(features)]
    
    # Scaling
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)
    
    # K-Means
    kmeans = KMeans(n_clusters=n_clusters, random_state=42, n_init=10)
    clusters = kmeans.fit_predict(X_scaled)
    
    # Map descriptive labels based on cluster centers
    # This is a heuristic mapping based on typical NBA archetypes
    centers = kmeans.cluster_centers_
    # Centers are scaled. Let's look at which features are high for each center.
    three = list(features).index('three_pt_rate') if 'three_pt_rate' in features else None
    labels = []
    for i in range(n_clusters):
        center = centers[i]
        # Heuristic rules (index mapping: 0:pts, 1:ts, 2:ast, 3:usg, 4:oreb, 5:dreb, 6:stl, 7:blk)
        if center[2] > 1.0 and center[3] > 1.0:
            labels.append("Offensive Engine")
        elif center[4] > 1.0 and center[7] > 1.0:
            labels.append("Rim-Running Big")
        elif center[2] > 0.8:
            labels.append("Floor General")
        elif center[6] > 0.8 and center[0] < 0:
            labels.append("Defensive Specialist")
        elif center[0] > 1.0:
            labels.append("Pure Scorer")
        elif center[5] > 0.8:
            labels.append("Glass Cleaner")
        elif center[6] > 0.5 and center[0] > 0 and three is not None and center[three] > 0:
            labels.append("3-and-D Wing")
        else:
            labels.append("Rotation Piece")
    
    # Assign labels to rows
    cluster_labels = [labels[c] for c in clusters]
    
    # Dimensionality Reduction (PCA)
    pca = PCA(n_components=2)
    X_pca = pca.fit_transform(X_scaled)
    
    # Combine results
    results_df = pd.DataFrame({
        'player_id': df['player_id'],
        'player_name': df['player_name'],
        'PC1': X_pca[:, 0],
        'PC2': X_pca[:, 1],
        'cluster_label': cluster_labels,
        'cluster_id': clusters
    })
    
    return results_df

def get_player_profile(player_name, stats_df, cluster_df, pct_df):
    """Helper to aggregate a player's metrics for the AI analyst."""
    player_stats = stats_df[stats_df['player_name'] == player_name].iloc[0]
    pid = player_stats['player_id']
    player_cluster = cluster_df[cluster_df['player_id'] == pid].iloc[0]
    player_pct = pct_df[pct_df['player_id'] == pid].iloc[0]
    
    profile = {
        'name': player_name,
        'archetype': player_cluster['cluster_label'],
        'percentiles': player_pct.to_dict(),
        'base_stats': player_stats.to_dict()
    }
    return profile
