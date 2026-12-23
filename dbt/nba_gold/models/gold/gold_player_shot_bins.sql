-- Half-court shot density for each player-season on a 2 ft x 2 ft grid (coordinates are in tenths of a foot).
-- bin_x 0..24 spans the sideline-to-sideline width; bin_y 0..23 runs from the baseline to about 45 ft out.
with shots as (
    select
        player_id, season, shot_made,
        least(greatest(floor((loc_x + 250) / 20), 0), 24)::int as bin_x,
        floor((loc_y + 50) / 20)::int                          as bin_y
    from {{ source('silver', 'shots') }}
    where loc_y <= 420
)
select
    player_id || '-' || season || '-' || bin_x || '-' || bin_y as player_season_bin_key,
    player_id,
    season,
    bin_x,
    bin_y,
    count(*)        as fga,
    sum(shot_made)  as fgm
from shots
group by all
