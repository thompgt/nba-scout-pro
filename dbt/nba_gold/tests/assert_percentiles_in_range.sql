-- Fails if any percentile falls outside 0-100.
select * from {{ ref('gold_player_season_percentiles') }}
where pts_per100_pctl not between 0 and 100 or ts_pct_pctl not between 0 and 100
   or usg_pct_pctl not between 0 and 100 or stl_per100_pctl not between 0 and 100
