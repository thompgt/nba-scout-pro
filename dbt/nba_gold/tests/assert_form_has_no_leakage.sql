-- A player's first game of a season has no prior games, so its rolling features must be null.
select * from {{ ref('gold_player_game_form') }}
where prior_games = 0 and (pts_l10 is not null or min_l10 is not null)
