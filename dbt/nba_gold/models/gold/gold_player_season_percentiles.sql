-- League percentiles (0-100) within each season, among qualified players only.
{% set metrics = ['pts_per100', 'ts_pct', 'ast_pct', 'usg_pct', 'oreb_pct', 'dreb_pct', 'stl_per100', 'blk_per100', 'tov_per100', 'net_rating'] %}
select
    player_season_key,
    player_id,
    season,
    player_name,
    team_abbreviation,
    {%- for m in metrics %}
    round(100 * percent_rank() over (partition by season order by {{ m }} {{ 'desc' if m == 'tov_per100' else 'asc' }}), 1) as {{ m }}_pctl{{ ',' if not loop.last }}
    {%- endfor %}
from {{ ref('gold_player_season_profile') }}
where is_qualified
