from nba_api.stats.endpoints import leaguedashplayerstats

raw_data = leaguedashplayerstats.LeagueDashPlayerStats(
    season='2023-24',
    measure_type_detailed_defense='Advanced'
).get_data_frames()[0]

print("Advanced Stats Columns:")
print(raw_data.columns.tolist())
