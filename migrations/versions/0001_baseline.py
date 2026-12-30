"""Baseline: the eight gold tables exactly as publish has created them so far.

On a database that already has them this changes nothing; on an empty one it creates them, so both reach the next
migration in the same state. The odd types (fgm as text) are what the old publish produced; 0002 corrects them.
"""
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

TABLES = [
    """
    create table if not exists gold.player_archetype_mix (
        player_archetype_key text primary key, player_season_key text, player_id bigint, season text,
        cluster_id bigint, archetype text, weight double precision
    )
    """,
    """
    create table if not exists gold.player_archetypes (
        player_season_key text primary key, player_id bigint, season text, player_name text, cluster_id bigint,
        archetype text, pc1 double precision, pc2 double precision
    )
    """,
    """
    create table if not exists gold.player_game_form (
        player_game_key text primary key, player_id bigint, game_id text, season text, game_date date,
        team_abbreviation text, matchup text, is_home boolean, wl text, min double precision, pts bigint,
        reb bigint, ast bigint, stl bigint, blk bigint, tov bigint, fga bigint, fta bigint,
        plus_minus double precision, prior_games bigint, days_rest double precision, min_l10 double precision,
        pts_l10 double precision, reb_l10 double precision, ast_l10 double precision, ts_pct_l10 double precision
    )
    """,
    """
    create table if not exists gold.player_season_percentiles (
        player_season_key text primary key, player_id bigint, season text, player_name text, team_abbreviation text,
        pts_per100_pctl double precision, ts_pct_pctl double precision, ast_pct_pctl double precision,
        usg_pct_pctl double precision, oreb_pct_pctl double precision, dreb_pct_pctl double precision,
        stl_per100_pctl double precision, blk_per100_pctl double precision, tov_per100_pctl double precision,
        net_rating_pctl double precision
    )
    """,
    """
    create table if not exists gold.player_season_profile (
        player_season_key text primary key, player_id bigint, season text, player_name text, team_id bigint,
        team_abbreviation text, age double precision, gp bigint, min_total double precision, mpg double precision,
        poss bigint, pace double precision, pts_pg double precision, reb_pg double precision,
        ast_pg double precision, pts_per100 double precision, reb_per100 double precision,
        ast_per100 double precision, stl_per100 double precision, blk_per100 double precision,
        tov_per100 double precision, three_pt_rate double precision, ft_rate double precision,
        fg_pct double precision, fg3_pct double precision, ft_pct double precision, ts_pct double precision,
        efg_pct double precision, usg_pct double precision, ast_pct double precision, oreb_pct double precision,
        dreb_pct double precision, reb_pct double precision, off_rating double precision,
        def_rating double precision, net_rating double precision, pie double precision, is_qualified boolean,
        image_url text, stl_pg double precision, blk_pg double precision
    )
    """,
    """
    create table if not exists gold.player_shot_bins (
        player_season_bin_key text primary key, player_id bigint, season text, bin_x integer, bin_y integer,
        fga bigint, fgm text
    )
    """,
    """
    create table if not exists gold.player_shot_zones (
        player_season_zone_key text primary key, player_id bigint, season text, shot_zone_basic text, fga bigint,
        fgm text, fg_pct double precision, fga_share double precision
    )
    """,
    """
    create table if not exists gold.player_true_impact (
        player_season_key text primary key, player_id bigint, season text, player_name text, team_abbreviation text,
        games_on bigint, games_off bigint, identifiable boolean, plus_minus_pg double precision,
        net_rating double precision, on_margin double precision, off_margin double precision,
        naive_on_off double precision, cast_talent_on double precision, cast_pctl double precision,
        psm_ate double precision, psm_lo double precision, psm_hi double precision,
        psm_matched_share double precision, smd_before double precision, smd_after double precision,
        dml_theta double precision, dml_se double precision, dml_lo double precision, dml_hi double precision,
        overlap_min double precision, overlap_max double precision, true_impact double precision,
        exp_min double precision, cast_value double precision, apm double precision, apm_se double precision,
        apm_off double precision, apm_def double precision, box_prior double precision,
        true_impact_se double precision
    )
    """,
]


def upgrade() -> None:
    op.execute("create schema if not exists gold")
    for ddl in TABLES:
        op.execute(ddl)


def downgrade() -> None:
    raise NotImplementedError("Forward only: gold can always be republished from the lake")
