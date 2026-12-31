import { METRICS, type MetricKey, type SeasonStats } from "./metrics.ts";

/** What "style" means here: how a player is used, not how well he does it, so shooting efficiency is left out.
 *  Chosen by a check on 2025-26 and 2026-27: with these nine, a player's own other season is among his five closest
 *  matches 54% of the time, against 40% for the eight stats the archetypes use. */
export const STYLE = ["pts_per100", "usg_pct", "ast_pct", "three_pt_rate", "ft_rate", "oreb_pct", "dreb_pct",
  "stl_per100", "blk_per100"] as const satisfies readonly MetricKey[];

const NOTABLE = 0.75; // standard deviations before a difference is worth naming

export type Closeness = "Very close" | "Close" | "Loose";
export type Match = { player: SeasonStats; distance: number; closeness: Closeness; differences: string[] };

const quantile = (sorted: number[], q: number) => sorted[Math.min(sorted.length - 1, Math.floor(q * sorted.length))];
const dist = (a: number[], b: number[]) => Math.sqrt(a.reduce((s, v, i) => s + (v - b[i]) ** 2, 0));

/** The season's closest players by style: straight-line distance after putting every stat on the same scale. */
export function similarPlayers(rows: SeasonStats[], playerId: number, count = 5): Match[] {
  const pool = rows.filter((r) => STYLE.every((k) => r[k] != null));
  const me = pool.findIndex((r) => r.player_id === playerId);
  if (me < 0 || pool.length < 3) return [];
  const scales = STYLE.map((k) => {
    const xs = pool.map((r) => r[k]!);
    const mean = xs.reduce((s, x) => s + x, 0) / xs.length;
    return { mean, sd: Math.sqrt(xs.reduce((s, x) => s + (x - mean) ** 2, 0) / xs.length) || 1 };
  });
  const z = pool.map((r) => STYLE.map((k, i) => (r[k]! - scales[i].mean) / scales[i].sd));

  // How near a match is depends on what is usual: compare with every player's distance to his own nearest match
  const nearest = z.map((a, i) => z.reduce((m, b, j) => (i === j ? m : Math.min(m, dist(a, b))), Infinity)).sort((a, b) => a - b);
  const [typical, far] = [quantile(nearest, 0.5), quantile(nearest, 0.9)];

  return pool
    .map((player, i) => ({ player, i, distance: dist(z[me], z[i]) }))
    .filter((m) => m.i !== me)
    .sort((a, b) => a.distance - b.distance)
    .slice(0, count)
    .map(({ player, i, distance }) => ({
      player,
      distance,
      closeness: distance <= typical ? "Very close" : distance <= far ? "Close" : "Loose",
      differences: STYLE.map((k, f) => ({ k, gap: z[i][f] - z[me][f] }))
        .filter((d) => Math.abs(d.gap) >= NOTABLE)
        .sort((a, b) => Math.abs(b.gap) - Math.abs(a.gap))
        .slice(0, 2)
        .map((d) => `${d.gap > 0 ? "higher" : "lower"} ${METRICS[d.k].label.toLowerCase()}`),
    }));
}
