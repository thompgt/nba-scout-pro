import "server-only";
import { cacheLife, cacheTag } from "next/cache";
import { sql } from "./db";
import type { GameRow } from "./form";
import type { SeasonStats } from "./metrics";
import type { ArchetypePoint, ArchetypeWeight, ImpactRow, PlayerOption, Profile, ShotBin, ShotZone } from "./types";

// Gold tables change only when the pipeline publishes, so cache reads for hours.
// After a publish the pipeline calls POST /api/revalidate, which clears everything tagged "gold".
function goldCache() {
  cacheLife("hours");
  cacheTag("gold");
}

export async function getSeasons(): Promise<string[]> {
  "use cache";
  goldCache();
  const rows = await sql`select distinct season from gold.player_season_profile order by season desc`;
  return rows.map((r) => r.season as string);
}

export async function getPlayers(season: string): Promise<PlayerOption[]> {
  "use cache";
  goldCache();
  const rows = await sql`
    select player_id::int as player_id, player_name, team_abbreviation
    from gold.player_season_profile
    where season = ${season} and is_qualified
    order by player_name`;
  return rows as unknown as PlayerOption[];
}

export async function getProfile(season: string, playerId: number): Promise<Profile | null> {
  "use cache";
  goldCache();
  const rows = await sql`
    select p.player_id::int as player_id, p.player_name, p.team_abbreviation, p.season,
           p.age::float8 as age, p.gp::int as gp, p.mpg::float8 as mpg,
           p.pts_pg::float8 as pts_pg, p.reb_pg::float8 as reb_pg, p.ast_pg::float8 as ast_pg,
           p.stl_pg::float8 as stl_pg, p.blk_pg::float8 as blk_pg, p.pts_per100::float8 as pts_per100,
           p.ts_pct::float8 as ts_pct, p.usg_pct::float8 as usg_pct, p.ast_pct::float8 as ast_pct,
           p.net_rating::float8 as net_rating, p.image_url, a.archetype,
           to_jsonb(c) - 'player_season_key' - 'player_id' - 'season' - 'player_name' - 'team_abbreviation' as percentiles
    from gold.player_season_profile p
    left join gold.player_archetypes a using (player_season_key)
    left join gold.player_season_percentiles c using (player_season_key)
    where p.season = ${season} and p.player_id = ${playerId}`;
  return (rows[0] as unknown as Profile | undefined) ?? null;
}

export async function getArchetypeMap(season: string): Promise<ArchetypePoint[]> {
  "use cache";
  goldCache();
  const rows = await sql`
    select player_id::int as player_id, player_name, archetype, pc1::float8 as pc1, pc2::float8 as pc2
    from gold.player_archetypes where season = ${season}`;
  return rows as unknown as ArchetypePoint[];
}

/** Soft archetypes: the player's style as a mix of the season's archetypes (PyTorch, pipeline/soft_archetypes.py). */
export async function getArchetypeMix(season: string, playerId: number): Promise<ArchetypeWeight[]> {
  "use cache";
  goldCache();
  const rows = await sql`
    select archetype, weight::float8 as weight
    from gold.player_archetype_mix
    where season = ${season} and player_id = ${playerId}
    order by weight desc`;
  return rows as unknown as ArchetypeWeight[];
}

export async function getShotBins(season: string, playerId: number): Promise<ShotBin[]> {
  "use cache";
  goldCache();
  const rows = await sql`
    select bin_x::int as bin_x, bin_y::int as bin_y, fga::int as fga, fgm::int as fgm
    from gold.player_shot_bins where season = ${season} and player_id = ${playerId}`;
  return rows as unknown as ShotBin[];
}

export async function getShotZones(season: string, playerId: number): Promise<ShotZone[]> {
  "use cache";
  goldCache();
  const rows = await sql`
    select shot_zone_basic, fga::int as fga, fgm::int as fgm, fg_pct::float8 as fg_pct, fga_share::float8 as fga_share
    from gold.player_shot_zones where season = ${season} and player_id = ${playerId}
    order by fga desc`;
  return rows as unknown as ShotZone[];
}

/** Every game that counts towards form (regular season, play-in, playoffs), oldest first. */
export async function getGames(season: string, playerId: number): Promise<GameRow[]> {
  "use cache";
  goldCache();
  const rows = await sql`
    select to_char(game_date, 'YYYY-MM-DD') as game_date, matchup, wl, min::float8 as min,
           pts::int as pts, reb::int as reb, ast::int as ast, fga::int as fga, fta::int as fta,
           plus_minus::float8 as plus_minus
    from gold.player_game_form where season = ${season} and player_id = ${playerId}
    order by game_date, game_id`;
  return rows as unknown as GameRow[];
}

export async function getImpact(season: string): Promise<ImpactRow[]> {
  "use cache";
  goldCache();
  const rows = await sql`
    select player_id::int as player_id, player_name, team_abbreviation, season,
           games_on::int as games_on, games_off::int as games_off, exp_min::float8 as exp_min, identifiable,
           plus_minus_pg::float8 as plus_minus_pg, net_rating::float8 as net_rating,
           on_margin::float8 as on_margin, off_margin::float8 as off_margin, naive_on_off::float8 as naive_on_off,
           cast_value::float8 as cast_value, cast_pctl::float8 as cast_pctl,
           apm::float8 as apm, apm_se::float8 as apm_se, apm_off::float8 as apm_off, apm_def::float8 as apm_def,
           box_prior::float8 as box_prior,
           true_impact::float8 as true_impact, true_impact_se::float8 as true_impact_se
    from gold.player_true_impact
    where season = ${season}
    order by true_impact desc nulls last, player_name`;
  return rows as unknown as ImpactRow[];
}

/** All qualified players of a season with every metric in lib/metrics.ts. Shots taken come from the shot zones. */
export async function getSeasonStats(season: string): Promise<SeasonStats[]> {
  "use cache";
  goldCache();
  const rows = await sql`
    select p.player_id::int as player_id, p.player_name, p.team_abbreviation, a.archetype,
           p.gp::float8 as gp, p.mpg::float8 as mpg, p.min_total::float8 as min_total, p.poss::float8 as poss,
           p.pts_pg::float8 as pts_pg, p.reb_pg::float8 as reb_pg, p.ast_pg::float8 as ast_pg, p.pts_per100::float8 as pts_per100,
           p.stl_per100::float8 as stl_per100, p.blk_per100::float8 as blk_per100, p.tov_per100::float8 as tov_per100, p.usg_pct::float8 as usg_pct,
           p.ts_pct::float8 as ts_pct, p.efg_pct::float8 as efg_pct, p.fg3_pct::float8 as fg3_pct, p.ft_pct::float8 as ft_pct,
           p.three_pt_rate::float8 as three_pt_rate, p.ft_rate::float8 as ft_rate, p.ast_pct::float8 as ast_pct, p.oreb_pct::float8 as oreb_pct,
           p.dreb_pct::float8 as dreb_pct, p.net_rating::float8 as net_rating,
           coalesce(z.fga, 0)::float8 as fga,
           i.true_impact::float8 as true_impact, i.apm_off::float8 as apm_off, i.apm_def::float8 as apm_def
    from gold.player_season_profile p
    left join gold.player_archetypes a using (player_season_key)
    left join gold.player_true_impact i using (player_season_key)
    left join (select player_id, sum(fga) as fga from gold.player_shot_zones where season = ${season} group by player_id) z
           on z.player_id = p.player_id
    where p.season = ${season} and p.is_qualified
    order by p.player_name`;
  return rows as unknown as SeasonStats[];
}
