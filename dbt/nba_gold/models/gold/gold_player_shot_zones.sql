-- Shot diet and efficiency by zone for each player-season.
with z as (
    select player_id, season, shot_zone_basic, count(*) as fga, sum(shot_made) as fgm
    from {{ source('silver', 'shots') }}
    group by all
)
select
    player_id || '-' || season || '-' || shot_zone_basic          as player_season_zone_key,
    player_id,
    season,
    shot_zone_basic,
    fga,
    fgm,
    round(fgm / fga, 4)                                           as fg_pct,
    round(fga / sum(fga) over (partition by player_id, season), 4) as fga_share
from z
