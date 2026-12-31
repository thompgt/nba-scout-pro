import { mixOverlap } from "./archetypes.ts"; // full names so `npm test` can run these without a build
import { formSummary, WINDOW, type GameRow } from "./form.ts";
import { impactGapIsNoise, ordinal, signed } from "./impact.ts";
import { PERCENTILE_LABELS, type ArchetypeWeight, type ImpactRow, type Profile, type ShotZone } from "./types.ts";

const pct = (v: number | null) => (v == null ? "n/a" : `${(v * 100).toFixed(1)}%`);
const one = (v: number) => v.toFixed(1);

/** What the page shows about a player beyond the season line. */
export type Evidence = { impact?: ImpactRow; mix: ArchetypeWeight[]; zones: ShotZone[]; games: GameRow[] };

function describeImpact(r: ImpactRow | undefined): string {
  if (r?.true_impact == null) return "- Estimated impact: not available";
  const range = r.true_impact_se == null ? ""
    : `, likely range ${signed(r.true_impact - 1.645 * r.true_impact_se)} to ${signed(r.true_impact + 1.645 * r.true_impact_se)}`;
  return `- Estimated impact (team points of margin per 48 minutes, adjusted for teammates and opponents): ${signed(r.true_impact)}` +
    ` (${ordinal(r.pctl?.true_impact)} percentile${range}). Rough split: offense ${signed(r.apm_off)}, defense ${signed(r.apm_def)}.` +
    ` Raw plus-minus per game ${signed(r.plus_minus_pg)} (${ordinal(r.pctl?.plus_minus_pg)} percentile)`;
}

const unit = (key: string) => (key === "ts" ? "%" : "");

function describeForm(games: GameRow[]): string {
  const form = formSummary(games);
  if (!form) return "- Recent form: too few games to judge";
  const parts = form.filter((m) => m.recent != null && m.season != null)
    .map((m) => `${m.label.replace("%", "")} ${one(m.recent!)}${unit(m.key)} vs ${one(m.season!)}${unit(m.key)}`);
  return `- Last ${WINDOW} games vs all ${games.length} games (playoffs included): ${parts.join(", ")}`;
}

/** One player as text for the scouting-report prompt. A missing value is said to be missing: written as 0 it would
 *  tell the model that a low-minutes player ranks last in the league. */
export function describe(p: Profile, e?: Evidence): string {
  const ranks = Object.entries(PERCENTILE_LABELS).map(([k, label]) => ({ label, rank: p.percentiles?.[k] ?? null }));
  const pctl = ranks.every((r) => r.rank == null)
    ? "not ranked (too few games or minutes this season; do not guess a ranking)"
    : ranks.map((r) => `${r.label} ${r.rank == null ? "n/a" : Math.round(r.rank)}`).join(", ");
  const lines = [
    `### ${p.player_name} (${p.team_abbreviation}, ${p.archetype ?? "unclassified"})`,
    `- ${p.gp} GP, ${p.mpg.toFixed(1)} MPG; ${one(p.pts_pg)} PTS, ${one(p.reb_pg)} REB, ${one(p.ast_pg)} AST, ${one(p.stl_pg)} STL, ${one(p.blk_pg)} BLK per game`,
    `- True shooting ${pct(p.ts_pct)}, usage ${pct(p.usg_pct)}, net rating ${p.net_rating ?? "n/a"}`,
    `- League percentiles (0-100): ${pctl}`,
  ];
  if (!e) return lines.join("\n");
  const mix = e.mix.filter((m) => m.weight >= 0.05).map((m) => `${m.archetype} ${Math.round(m.weight * 100)}%`);
  const zones = e.zones.filter((z) => z.shot_zone_basic !== "Backcourt" && z.fga_share >= 0.02)
    .map((z) => `${z.shot_zone_basic} ${pct(z.fga_share)} of shots, made ${pct(z.fg_pct)}${z.fga < 50 ? ` (only ${z.fga} shots)` : ""}`);
  return [
    ...lines,
    `- Style blend: ${mix.join(", ") || "not available"}`,
    `- Shot zones: ${zones.join("; ") || "not available"}`,
    describeImpact(e.impact),
    describeForm(e.games),
  ].join("\n");
}

/** Conclusions worked out here, because a language model is unreliable at arithmetic and at judging uncertainty. */
export function describeComparison(a: Profile, b: Profile, ea: Evidence, eb: Evidence): string {
  const lines: string[] = [];
  const [ia, ib] = [ea.impact, eb.impact];
  if (ia?.true_impact != null && ib?.true_impact != null) {
    const leader = ia.true_impact > ib.true_impact ? a : b;
    lines.push(impactGapIsNoise(ia, ib)
      ? "- Impact: too close to call. The gap is smaller than the margin of error, so do not name a leader."
      : `- Impact: ${leader.player_name} rates higher, by more than the margin of error.`);
  }
  const overlap = mixOverlap(ea.mix, eb.mix);
  if (overlap != null) lines.push(`- Style overlap: ${Math.round(overlap * 100)}% (100% = identical blend, 0% = nothing in common)`);
  return lines.length ? `### Comparison\n${lines.join("\n")}` : "";
}
