import pandas as pd
from database import get_all_players_from_db, get_shot_coordinates
from ml_engine import calculate_percentiles, run_clustering_pipeline, get_player_profile
from ai_analyst import generate_scouting_report

def validate_pipeline():
    print("--- 1. Data Retrieval Test ---")
    df = get_all_players_from_db()
    print(f"Total players in DB: {len(df)}")
    if len(df) == 0:
        print("Error: No data in database.")
        return

    print("\n--- 2. ML Engine Test ---")
    pct_df = calculate_percentiles(df)
    cluster_df = run_clustering_pipeline(df)
    print("Clustering Sample:")
    print(cluster_df[['player_name', 'cluster_label']].head())
    
    # Check if we have some archetypes
    unique_labels = cluster_df['cluster_label'].unique()
    print(f"Unique Archetypes Found: {unique_labels}")

    print("\n--- 3. Shot Telemetry Test ---")
    # Test with a known player, e.g., LeBron James
    lebron = df[df['player_name'] == 'LeBron James']
    if not lebron.empty:
        p_id = lebron.iloc[0]['player_id']
        shots = get_shot_coordinates(p_id)
        print(f"LeBron James shots found: {len(shots)}")
    else:
        print("LeBron James not found in dataset.")

    print("\n--- 4. AI Analyst Test ---")
    p_a_name = "LeBron James"
    p_b_name = "Stephen Curry"
    
    if p_a_name in df['player_name'].values and p_b_name in df['player_name'].values:
        p_a_profile = get_player_profile(p_a_name, df, cluster_df, pct_df)
        p_b_profile = get_player_profile(p_b_name, df, cluster_df, pct_df)
        
        print(f"Generating scouting report for {p_a_name} vs {p_b_name}...")
        report = generate_scouting_report(p_a_profile, p_b_profile)
        print("\nGenerated Scouting Report:")
        print(report)
    else:
        print(f"Could not find {p_a_name} or {p_b_name} for AI test.")

if __name__ == "__main__":
    validate_pipeline()
