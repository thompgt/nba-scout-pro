import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
from database import get_all_players_from_db
from ml_engine import run_clustering_pipeline

def save_visualizations():
    df = get_all_players_from_db()
    if df.empty:
        return
    
    # 1. Base Stats Distribution
    plt.figure(figsize=(10, 6))
    sns.histplot(df['pts'], bins=20, kde=True, color='skyblue')
    plt.title('Distribution of Points Per Game (NBA 2023-24)')
    plt.xlabel('Points Per Game')
    plt.ylabel('Frequency')
    plt.savefig('scoring_dist.png', bbox_inches='tight')
    plt.close()

    # 2. Cluster Scatter Plot
    cluster_df = run_clustering_pipeline(df)
    plt.figure(figsize=(10, 6))
    sns.scatterplot(data=cluster_df, x='PC1', y='PC2', hue='cluster_label', palette='viridis', alpha=0.7)
    plt.title('NBA Player Archetypes (PCA Clustering)')
    plt.legend(bbox_to_anchor=(1.05, 1), loc='upper left')
    plt.tight_layout()
    plt.savefig('archetypes.png')
    plt.close()

if __name__ == "__main__":
    save_visualizations()