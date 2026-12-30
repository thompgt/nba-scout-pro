"""Players, teams, foreign keys, checks and indexes.

Existing rows are converted in place, so the app keeps its data. Form rows with no player-season (preseason-only
players) are removed because nothing can link to them; the next publish replaces all rows anyway.
"""
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

CHILDREN = ["player_season_percentiles", "player_game_form", "player_shot_bins", "player_shot_zones",
            "player_archetypes", "player_archetype_mix", "player_true_impact"]
KEYED = ["player_season_profile", "player_season_percentiles", "player_game_form", "player_archetypes",
         "player_archetype_mix", "player_true_impact"]  # tables with a player_season_key column
PERCENTILES = ["pts_per100", "ts_pct", "ast_pct", "usg_pct", "oreb_pct", "dreb_pct", "stl_per100", "blk_per100",
               "tov_per100", "net_rating"]


def upgrade() -> None:
    # Types: made shots were stored as text
    op.execute("alter table gold.player_shot_bins alter column fgm type bigint using fgm::bigint")
    op.execute("alter table gold.player_shot_zones alter column fgm type bigint using fgm::bigint")
    op.execute("alter table gold.player_game_form alter column game_date type date using game_date::date")
    op.execute("alter table gold.player_true_impact drop column if exists cast_talent_on")  # no longer computed, always null

    # Form rows need a player-season to link to
    op.execute("alter table gold.player_game_form add column if not exists player_season_key text")
    op.execute("update gold.player_game_form set player_season_key = player_id || '-' || season")
    op.execute("""
        delete from gold.player_game_form f where not exists (
            select 1 from gold.player_season_profile p where p.season = f.season and p.player_id = f.player_id)
    """)

    # Players and teams: one row each, named as in their latest season
    op.execute("create table gold.player (player_id bigint primary key, player_name text not null)")
    op.execute("create table gold.team (team_id bigint primary key, team_abbreviation text not null unique)")
    op.execute("""
        insert into gold.player select distinct on (player_id) player_id, player_name
        from gold.player_season_profile order by player_id, season desc
    """)
    op.execute("""
        insert into gold.team select distinct on (team_id) team_id, team_abbreviation
        from gold.player_season_profile order by team_id, season desc
    """)

    # Keys. (season, player_id) identifies a player-season; the text key must agree with it.
    op.execute("""
        alter table gold.player_season_profile
            alter column season set not null, alter column player_id set not null, alter column team_id set not null,
            alter column player_name set not null, alter column is_qualified set not null,
            add constraint player_season_profile_season_player_key unique (season, player_id),
            add constraint player_season_profile_player_fkey foreign key (player_id) references gold.player,
            add constraint player_season_profile_team_fkey foreign key (team_id) references gold.team,
            add constraint player_season_profile_season_check check (season ~ '^[0-9]{4}-[0-9]{2}$')
    """)
    for t in CHILDREN:
        op.execute(f"""
            alter table gold.{t}
                alter column season set not null, alter column player_id set not null,
                add constraint {t}_player_season_fkey foreign key (season, player_id)
                    references gold.player_season_profile (season, player_id)
        """)
    for t in KEYED:
        op.execute(f"""
            alter table gold.{t}
                alter column player_season_key set not null,
                add constraint {t}_key_check check (player_season_key = player_id || '-' || season)
        """)

    # Values that can only be wrong. A null percentile or estimate is allowed: it means "not enough data".
    for m in PERCENTILES:
        op.execute(f"""
            alter table gold.player_season_percentiles
                add constraint {m}_pctl_check check ({m}_pctl between 0 and 100)
        """)
    op.execute("alter table gold.player_true_impact add constraint cast_pctl_check check (cast_pctl between 0 and 100)")
    op.execute("""
        alter table gold.player_archetype_mix
            alter column archetype set not null, alter column weight set not null,
            add constraint player_archetype_mix_weight_check check (weight between 0 and 1)
    """)
    for t in ("player_shot_bins", "player_shot_zones"):
        op.execute(f"""
            alter table gold.{t}
                alter column fga set not null, alter column fgm set not null,
                add constraint {t}_makes_check check (fgm between 0 and fga)
        """)

    # The app reads one player-season at a time. The profile's unique constraint above already covers it, and the
    # one-row-per-player-season tables are too small for an index to help.
    op.execute("create index player_shot_bins_player_season_idx on gold.player_shot_bins (season, player_id)")
    op.execute("create index player_shot_zones_player_season_idx on gold.player_shot_zones (season, player_id)")
    op.execute("create index player_archetype_mix_player_season_idx on gold.player_archetype_mix (season, player_id)")
    op.execute("create index player_game_form_player_season_idx "
               "on gold.player_game_form (season, player_id, game_date)")


def downgrade() -> None:
    raise NotImplementedError("Forward only: gold can always be republished from the lake")
