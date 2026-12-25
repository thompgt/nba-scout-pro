-- Point-in-time player form: for each game, rolling stats over the previous 10 games ONLY
-- (the current game is excluded), so these are leakage-safe features for game-level models.
-- Regular season (002), playoffs (004) and play-in (005) only, like True Impact: preseason, All-Star and
-- NBA Cup final games do not count as form. Players with no season profile (nothing to attach form to, e.g. a
-- playoff-only debut) are left out, so every row links to a player-season.
with games as (
    select *, sum(pts) over w10 as pts_l10, sum(fga) over w10 as fga_l10, sum(fta) over w10 as fta_l10
    from {{ source('silver', 'player_game_logs') }}
    where left(game_id, 3) in ('002', '004', '005')
      and (player_id, season) in (select (player_id, season) from {{ ref('gold_player_season_profile') }})
    window w10 as (partition by player_id, season order by game_date, game_id rows between 10 preceding and 1 preceding)
)
select
    player_id || '-' || game_id                                       as player_game_key,
    player_id || '-' || season                                        as player_season_key,
    player_id,
    game_id,
    season,
    game_date,
    team_abbreviation,
    matchup,
    contains(matchup, '@') = false                                     as is_home,
    wl,
    min, pts, reb, ast, stl, blk, tov, fga, fta, plus_minus,
    row_number() over p - 1                                            as prior_games,
    date_diff('day', lag(game_date) over p, game_date)                 as days_rest,
    round(avg(min) over w10, 2)                                        as min_l10,
    round(avg(pts) over w10, 2)                                        as pts_l10,
    round(avg(reb) over w10, 2)                                        as reb_l10,
    round(avg(ast) over w10, 2)                                        as ast_l10,
    round(pts_l10 / nullif(2 * (fga_l10 + 0.44 * fta_l10), 0), 4)      as ts_pct_l10
from games
window
    p   as (partition by player_id, season order by game_date, game_id),
    w10 as (partition by player_id, season order by game_date, game_id rows between 10 preceding and 1 preceding)
