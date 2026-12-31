import { PERCENTILE_LABELS, type Profile } from "./types.ts"; // full name so `npm test` can run it without a build

const pct = (v: number | null) => (v == null ? "n/a" : (v * 100).toFixed(1));

/** One player as text for the scouting-report prompt. A missing value is said to be missing: written as 0 it would
 *  tell the model that a low-minutes player ranks last in the league. */
export function describe(p: Profile): string {
  const ranks = Object.entries(PERCENTILE_LABELS).map(([k, label]) => ({ label, rank: p.percentiles?.[k] ?? null }));
  const pctl = ranks.every((r) => r.rank == null)
    ? "not ranked (too few games or minutes this season; do not guess a ranking)"
    : ranks.map((r) => `${r.label} ${r.rank == null ? "n/a" : Math.round(r.rank)}`).join(", ");
  return [
    `### ${p.player_name} (${p.team_abbreviation}, ${p.archetype ?? "unclassified"})`,
    `- ${p.gp} GP, ${p.mpg.toFixed(1)} MPG; ${p.pts_pg} PTS, ${p.reb_pg} REB, ${p.ast_pg} AST, ${p.stl_pg} STL, ${p.blk_pg} BLK per game`,
    `- TS% ${pct(p.ts_pct)}, USG% ${pct(p.usg_pct)}, net rating ${p.net_rating ?? "n/a"}`,
    `- League percentiles (0-100): ${pctl}`,
  ].join("\n");
}
