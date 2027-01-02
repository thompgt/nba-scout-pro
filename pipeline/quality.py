"""Data quality limits: a build that breaks one is held, so `publish` refuses it and the last good build stays live.

The silver contracts already reject impossible rows (negative counts, 80-minute games). These limits catch what row
checks cannot see: rows that never arrived, tables that disagree, and a build with less data than the one before it.

Each limit compares parts of the data that must agree whatever the date, so none expects a minimum number of games,
players or shots that a season in its first weeks would not have. Two more allowances keep normal data from tripping:
- Game checks use settled games only. The endpoints are called minutes apart and can lag on the latest games.
- Counts that should be zero may reach 1% or a single case, whichever is more, so one odd record in a small
  sample does not hold a build.

Limits on the models themselves (silhouette, agreement of the cross-checks) are not set here: they need the values of
several real builds (docs/PRD.md, MO-6).
"""
from __future__ import annotations

import duckdb

from .impact import GAME_TYPES, MIN_GAMES

SETTLED_DAYS = 2  # a game counts as settled this long before the latest game in the logs
ODD_SHARE = 0.01
# One team is 1/30 of the league. A failed team call leaves that team's shots out without an error, and this catches it.
MIN_SHOT_COVERAGE = 0.98
# Season totals and game logs come from separate calls. They should agree; the margin allows for stat corrections,
# and the extra minutes for one full night (15 games x 480 minutes) that one call has and the other does not.
MINUTES_TOLERANCE, NIGHT_MINUTES = 0.05, 15 * 480
# 240 player-minutes without overtime. Five below allows for rounded minutes; a missing rotation player is more.
MIN_TEAM_MINUTES = 235
# Season scoring averages since 1996-97 have stayed between about 92 and 116 points per team.
TEAM_POINTS = (80.0, 140.0)
MIN_POINTS_SAMPLE = 20  # team-games: enough that the average of ordinary games stays well inside the range
MAX_SHRINK = 0.01  # a season only gains rows; this allows for corrections
GROWING = {"players": "players", "games": "games", "player_games": "player-games", "shots": "shots"}
# What the archetype and impact models read from a qualified player's profile
MODEL_INPUTS = ["pts_per100", "ts_pct", "ast_pct", "usg_pct", "oreb_pct", "dreb_pct", "stl_per100", "blk_per100",
                "three_pt_rate", "net_rating"]

Measures = dict[str, dict[str, float]]  # season -> measure -> value

_MEASURES = f"""
with logs as (
    select *, game_date::date <= max(game_date::date) over (partition by season) - {SETTLED_DAYS} as settled,
           left(game_id, 3) = '002' as regular
    from silver.player_game_logs where left(game_id, 3) in {GAME_TYPES}
),
team_games as (
    select season, game_id, team_id, settled, sum(min) as minutes, sum(pts) as pts
    from logs group by all
),
games as (select season, game_id, settled, count(*) as teams from team_games group by all),
seasons as (
    select season from silver.player_season_base union select season from silver.player_season_advanced
    union select season from silver.player_game_logs union select season from silver.shots
),
by_base as (
    select b.season, count(*) as players, count(*) filter (a.player_id is null) as no_advanced,
           sum(b.min_total) as season_minutes
    from silver.player_season_base b left join silver.player_season_advanced a using (player_id, season) group by all
),
by_advanced as (select season, count(*) as advanced from silver.player_season_advanced group by all),
by_log as (
    select season, count(*) as player_games, sum(min) filter (regular) as log_minutes,
           sum(min) filter (regular and settled) as settled_minutes, sum(fga) filter (regular and settled) as settled_fga,
           count(*) filter (settled) as settled_player_games,
           count(*) filter (settled and plus_minus is null) as no_plus_minus
    from logs group by all
),
by_team_game as (
    select season, count(*) filter (settled) as settled_team_games,
           count(*) filter (settled and minutes < {MIN_TEAM_MINUTES}) as short_team_games,
           avg(pts) filter (settled) as team_points
    from team_games group by all
),
by_game as (
    select season, count(*) filter (teams = 2) as games, count(*) filter (settled) as settled_games,
           count(*) filter (settled and teams <> 2) as one_sided_games
    from games group by all
),
by_shot as (
    select s.season, count(*) as shots, count(*) filter (g.settled and left(g.game_id, 3) = '002') as settled_shots
    from silver.shots s left join games g using (season, game_id) group by all
),
by_profile as (
    select season, count(*) as qualified,
           count(*) filter ({" or ".join(f"{c} is null or isnan({c})" for c in MODEL_INPUTS)}) as incomplete
    from gold.gold_player_season_profile where is_qualified group by all
)
select * from seasons
left join by_base using (season) left join by_advanced using (season) left join by_log using (season)
left join by_team_game using (season) left join by_game using (season) left join by_shot using (season)
left join by_profile using (season)
order by season
"""


def measure(con: duckdb.DuckDBPyConnection) -> Measures:
    """Everything the limits need, per season, from the staged silver tables and the dbt profile."""
    result = con.execute(_MEASURES)
    names = [d[0] for d in result.description]
    rows = [dict(zip(names, row)) for row in result.fetchall()]
    return {r.pop("season"): {k: round(float(v or 0), 2) for k, v in r.items()} for r in rows}


def measure_impact(con: duckdb.DuckDBPyConnection, measures: Measures) -> Measures:
    """Adds the number of qualified players with no impact rating, for seasons long enough to have ratings."""
    rated = dict(con.execute("select season, count(*) from gold.gold_player_true_impact group by season").fetchall())
    return {season: m | {"unrated": m["qualified"] - rated.get(season, 0) if m["games"] >= MIN_GAMES else 0.0}
            for season, m in measures.items()}


def _too_many(count: float, total: float) -> bool:
    return count > max(1, ODD_SHARE * total)


def season_failures(m: dict[str, float]) -> list[str]:
    """The limits one season breaks, each with the value found."""
    tables = {"players": "season totals", "advanced": "advanced stats", "player_games": "game logs", "shots": "shots"}
    if missing := [label for key, label in tables.items() if not m[key]]:
        return [f"no rows for {', '.join(missing)}"]  # the other limits would only repeat this

    out = []
    few = f"(limit: {ODD_SHARE:.0%} or 1)"
    for count, total, what in (
        ("no_advanced", "players", "players have no advanced stats"),
        ("one_sided_games", "settled_games", "games do not have exactly two teams in the game logs"),
        ("short_team_games", "settled_team_games", f"team-games have under {MIN_TEAM_MINUTES} player-minutes"),
        ("no_plus_minus", "settled_player_games", "player-games have no plus-minus"),
        ("incomplete", "qualified", "qualified players are missing a model input"),
        ("unrated", "qualified", "qualified players have no impact rating"),
    ):
        if _too_many(m.get(count, 0), m[total]):
            out.append(f"{m[count]:,.0f} of {m[total]:,.0f} {what} {few}")
    if m["settled_shots"] < MIN_SHOT_COVERAGE * m["settled_fga"]:
        out.append(f"shots cover {m['settled_shots'] / m['settled_fga']:.1%} of the field-goal attempts in the game logs "
                   f"(limit: at least {MIN_SHOT_COVERAGE:.0%})")
    low = (1 - MINUTES_TOLERANCE) * m["settled_minutes"]
    high = (1 + MINUTES_TOLERANCE) * m["log_minutes"] + NIGHT_MINUTES
    if not low <= m["season_minutes"] <= high:
        out.append(f"season totals have {m['season_minutes']:,.0f} minutes but the game logs have {m['log_minutes']:,.0f} "
                   f"(limit: {low:,.0f} to {high:,.0f})")
    if m["settled_team_games"] >= MIN_POINTS_SAMPLE and not TEAM_POINTS[0] <= m["team_points"] <= TEAM_POINTS[1]:
        out.append(f"teams average {m['team_points']:.1f} points (limit: {TEAM_POINTS[0]:.0f} to {TEAM_POINTS[1]:.0f})")
    return out


def failures(measures: Measures, previous: Measures | None = None) -> list[str]:
    """Every broken limit, as readable text. `previous` holds the measures of the last build allowed to publish."""
    out = [f"{season}: {text}" for season, m in measures.items() for text in season_failures(m)]
    for season, before in (previous or {}).items():
        if season not in measures:
            out.append(f"{season}: the season is gone, but the last good build has it")
            continue
        for key, label in GROWING.items():
            now = measures[season][key]
            if now < (1 - MAX_SHRINK) * before[key]:
                out.append(f"{season}: {now:,.0f} {label}, down from {before[key]:,.0f} in the last good build "
                           f"(limit: {MAX_SHRINK:.0%} fewer)")
    return out
