-- One row per player-season: totals, per-game, pace-adjusted per-100-possession rates and advanced metrics.
with base as (select * from {{ source('silver', 'player_season_base') }}),
adv as (select * from {{ source('silver', 'player_season_advanced') }})

select
    base.player_id || '-' || base.season                        as player_season_key,
    base.player_id,
    base.season,
    base.player_name,
    base.team_id,
    base.team_abbreviation,
    base.age,
    base.gp,
    base.min_total,
    round(base.min_total / nullif(base.gp, 0), 2)                as mpg,
    adv.poss,
    adv.pace,
    round(base.pts / nullif(base.gp, 0), 2)                      as pts_pg,
    round(base.reb / nullif(base.gp, 0), 2)                      as reb_pg,
    round(base.ast / nullif(base.gp, 0), 2)                      as ast_pg,
    round(base.stl / nullif(base.gp, 0), 2)                      as stl_pg,
    round(base.blk / nullif(base.gp, 0), 2)                      as blk_pg,
    round(100.0 * base.pts / nullif(adv.poss, 0), 2)             as pts_per100,
    round(100.0 * base.reb / nullif(adv.poss, 0), 2)             as reb_per100,
    round(100.0 * base.ast / nullif(adv.poss, 0), 2)             as ast_per100,
    round(100.0 * base.stl / nullif(adv.poss, 0), 2)             as stl_per100,
    round(100.0 * base.blk / nullif(adv.poss, 0), 2)             as blk_per100,
    round(100.0 * base.tov / nullif(adv.poss, 0), 2)             as tov_per100,
    round(base.fg3a / nullif(base.fga, 0), 4)                    as three_pt_rate,
    round(base.fta / nullif(base.fga, 0), 4)                     as ft_rate,
    base.fg_pct, base.fg3_pct, base.ft_pct,
    adv.ts_pct, adv.efg_pct, adv.usg_pct, adv.ast_pct,
    adv.oreb_pct, adv.dreb_pct, adv.reb_pct,
    adv.off_rating, adv.def_rating, adv.net_rating, adv.pie,
    -- small-sample filter used by percentiles and downstream ML
    (base.gp >= {{ var('min_gp', 10) }} and base.min_total / nullif(base.gp, 0) >= {{ var('min_mpg', 10) }}) as is_qualified,
    'https://cdn.nba.com/headshots/nba/latest/260x190/' || base.player_id || '.png' as image_url
from base
join adv using (player_id, season)
