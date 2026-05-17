import os
import time
import pandas as pd
import numpy as np
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from nba_api.stats.endpoints import leaguedashplayerstats, shotchartdetail
from nba_api.stats.static import players

load_dotenv()

# Neon Database Connection
DATABASE_URL = os.getenv("NEON_DATABASE_URL")
if not DATABASE_URL:
    raise ValueError("NEON_DATABASE_URL environment variable is not set.")

engine = create_engine(DATABASE_URL)

def create_schema():
    """Creates the player_stats table in Neon Postgres."""
    with engine.connect() as conn:
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS player_stats (
                player_id INTEGER PRIMARY KEY,
                player_name TEXT,
                team_abbreviation TEXT,
                gp INTEGER,
                min FLOAT,
                pts FLOAT,
                reb FLOAT,
                ast FLOAT,
                stl FLOAT,
                blk FLOAT,
                fg_pct FLOAT,
                fg3_pct FLOAT,
                ft_pct FLOAT,
                usg_pct FLOAT,
                ts_pct FLOAT,
                ast_pct FLOAT,
                oreb_pct FLOAT,
                dreb_pct FLOAT,
                stl_pct FLOAT,
                blk_pct FLOAT,
                image_url TEXT,
                last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """))
        # Add column if table already existed without it
        try:
            conn.execute(text("ALTER TABLE player_stats ADD COLUMN image_url TEXT;"))
        except Exception:
            pass
        conn.commit()

def fetch_and_upsert_stats(season='2023-24'):
    """Fetches league stats and upserts into the database."""
    print(f"Fetching stats for {season} season...")
    
    # Standard and Advanced stats often require separate calls or specific parameters
    # leaguedashplayerstats provides most advanced metrics directly
    try:
        # Fetching general stats
        raw_data = leaguedashplayerstats.LeagueDashPlayerStats(
            season=season,
            measure_type_detailed_defense='Advanced'
        ).get_data_frames()[0]
        
        # We also need some base stats (FGA, FTA, PTS) to calculate TS% if not present
        base_data = leaguedashplayerstats.LeagueDashPlayerStats(
            season=season,
            measure_type_detailed_defense='Base'
        ).get_data_frames()[0]

        # Merge for complete dataset
        df = pd.merge(
            base_data[['PLAYER_ID', 'PLAYER_NAME', 'TEAM_ABBREVIATION', 'GP', 'MIN', 'PTS', 'REB', 'AST', 'STL', 'BLK', 'FG_PCT', 'FG3_PCT', 'FT_PCT', 'FGA', 'FTA']],
            raw_data[['PLAYER_ID', 'USG_PCT', 'AST_PCT', 'OREB_PCT', 'DREB_PCT']],
            on='PLAYER_ID'
        )

        # Approximate STL_PCT and BLK_PCT if missing (STL / MIN and BLK / MIN as proxies)
        df['STL_PCT'] = df['STL'] / df['MIN']
        df['BLK_PCT'] = df['BLK'] / df['MIN']
        df['STL_PCT'] = df['STL_PCT'].fillna(0)
        df['BLK_PCT'] = df['BLK_PCT'].fillna(0)

        # Calculate True Shooting Percentage
        # TS% = PTS / (2 * (FGA + 0.44 * FTA))
        df['TS_PCT'] = df['PTS'] / (2 * (df['FGA'] + 0.44 * df['FTA']))
        df['TS_PCT'] = df['TS_PCT'].replace([np.inf, -np.inf], 0).fillna(0)
        
        # Add Image URL based on PLAYER_ID
        df['IMAGE_URL'] = 'https://cdn.nba.com/headshots/nba/latest/260x190/' + df['PLAYER_ID'].astype(str) + '.png'

        # Select and rename columns to match schema
        final_df = df[[
            'PLAYER_ID', 'PLAYER_NAME', 'TEAM_ABBREVIATION', 'GP', 'MIN', 'PTS', 'REB', 'AST', 'STL', 'BLK',
            'FG_PCT', 'FG3_PCT', 'FT_PCT', 'USG_PCT', 'TS_PCT', 'AST_PCT', 'OREB_PCT', 'DREB_PCT', 'STL_PCT', 'BLK_PCT', 'IMAGE_URL'
        ]].rename(columns={
            'PLAYER_ID': 'player_id',
            'PLAYER_NAME': 'player_name',
            'TEAM_ABBREVIATION': 'team_abbreviation',
            'GP': 'gp', 'MIN': 'min', 'PTS': 'pts', 'REB': 'reb', 'AST': 'ast', 'STL': 'stl', 'BLK': 'blk',
            'FG_PCT': 'fg_pct', 'FG3_PCT': 'fg3_pct', 'FT_PCT': 'ft_pct', 'USG_PCT': 'usg_pct',
            'TS_PCT': 'ts_pct', 'AST_PCT': 'ast_pct', 'OREB_PCT': 'oreb_pct', 'DREB_PCT': 'dreb_pct',
            'STL_PCT': 'stl_pct', 'BLK_PCT': 'blk_pct', 'IMAGE_URL': 'image_url'
        })

        # Upsert into Postgres
        with engine.connect() as conn:
            for _, row in final_df.iterrows():
                upsert_query = text("""
                    INSERT INTO player_stats (
                        player_id, player_name, team_abbreviation, gp, min, pts, reb, ast, stl, blk,
                        fg_pct, fg3_pct, ft_pct, usg_pct, ts_pct, ast_pct, oreb_pct, dreb_pct, stl_pct, blk_pct, image_url
                    ) VALUES (
                        :player_id, :player_name, :team_abbreviation, :gp, :min, :pts, :reb, :ast, :stl, :blk,
                        :fg_pct, :fg3_pct, :ft_pct, :usg_pct, :ts_pct, :ast_pct, :oreb_pct, :dreb_pct, :stl_pct, :blk_pct, :image_url
                    )
                    ON CONFLICT (player_id) DO UPDATE SET
                        player_name = EXCLUDED.player_name,
                        team_abbreviation = EXCLUDED.team_abbreviation,
                        gp = EXCLUDED.gp,
                        min = EXCLUDED.min,
                        pts = EXCLUDED.pts,
                        reb = EXCLUDED.reb,
                        ast = EXCLUDED.ast,
                        stl = EXCLUDED.stl,
                        blk = EXCLUDED.blk,
                        fg_pct = EXCLUDED.fg_pct,
                        fg3_pct = EXCLUDED.fg3_pct,
                        ft_pct = EXCLUDED.ft_pct,
                        usg_pct = EXCLUDED.usg_pct,
                        ts_pct = EXCLUDED.ts_pct,
                        ast_pct = EXCLUDED.ast_pct,
                        oreb_pct = EXCLUDED.oreb_pct,
                        dreb_pct = EXCLUDED.dreb_pct,
                        stl_pct = EXCLUDED.stl_pct,
                        blk_pct = EXCLUDED.blk_pct,
                        image_url = EXCLUDED.image_url,
                        last_updated = CURRENT_TIMESTAMP;
                """)
                conn.execute(upsert_query, row.to_dict())
            conn.commit()
        print("Stats ingestion complete.")

    except Exception as e:
        print(f"Error fetching stats: {e}")
        time.sleep(2) # Simple backoff

def get_shot_coordinates(player_id, season='2023-24'):
    """Fetches shot coordinates for a specific player."""
    try:
        shot_data = shotchartdetail.ShotChartDetail(
            team_id=0,
            player_id=player_id,
            context_measure_simple='FGA',
            season_nullable=season,
            season_type_all_star='Regular Season'
        ).get_data_frames()[0]
        return shot_data[['LOC_X', 'LOC_Y', 'SHOT_MADE_FLAG']]
    except Exception as e:
        print(f"Error fetching shot data for {player_id}: {e}")
        return pd.DataFrame()

def get_all_players_from_db():
    """Retrieves all stored player stats."""
    return pd.read_sql("SELECT * FROM player_stats", engine)

if __name__ == "__main__":
    create_schema()
    fetch_and_upsert_stats()
