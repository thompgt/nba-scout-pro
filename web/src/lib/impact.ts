import type { ImpactRow } from "./types";

/** Prior SD of true player impact (points of margin per game). Plausible effects rarely exceed ~±10. */
export const PRIOR_SD = 4;

/** Normal-normal shrinkage: estimate * tau^2 / (tau^2 + se^2). Noisy small-sample estimates move toward 0,
 *  so rankings reflect evidence rather than luck. The SE is the larger of the DML SE and the PSM interval's. */
export function shrink(r: ImpactRow): number | null {
  if (r.true_impact == null) return null;
  const psmSe = r.psm_lo != null && r.psm_hi != null ? (r.psm_hi - r.psm_lo) / (2 * 1.645) : 0;
  const se = Math.max(r.dml_se ?? 0, psmSe, 0.5);
  return (r.true_impact * PRIOR_SD ** 2) / (PRIOR_SD ** 2 + se ** 2);
}

export const PCTL_METRICS = ["plus_minus_pg", "naive_on_off", "psm_ate", "dml_theta", "true_impact", "shrunk"] as const;
export type PctlMetric = (typeof PCTL_METRICS)[number];

/** Percentile (0-100) of each metric within the season. Causal metrics are ranked among players that have
 *  an estimate; raw plus-minus and naive on/off among the same pool, so the comparison is like for like. */
export function enrichImpact(rows: ImpactRow[]): ImpactRow[] {
  const withShrunk = rows.map((r) => ({ ...r, shrunk: shrink(r) }));
  const pool = withShrunk.filter((r) => r.identifiable);
  const sorted = Object.fromEntries(
    PCTL_METRICS.map((m) => [m, pool.map((r) => r[m]).filter((v): v is number => v != null).sort((a, b) => a - b)]),
  ) as Record<PctlMetric, number[]>;
  const rank = (m: PctlMetric, v: number | null | undefined) => {
    const xs = sorted[m];
    if (v == null || xs.length === 0) return null;
    let below = 0, equal = 0;
    for (const x of xs) { if (x < v) below++; else if (x === v) equal++; }
    return Math.round((100 * (below + equal / 2)) / xs.length);
  };
  return withShrunk
    .map((r) => ({ ...r, pctl: Object.fromEntries(PCTL_METRICS.map((m) => [m, r.identifiable ? rank(m, r[m]) : null])) as Record<PctlMetric, number | null> }))
    .sort((a, b) => (b.shrunk ?? -Infinity) - (a.shrunk ?? -Infinity));
}

export const ordinal = (n: number | null | undefined) => {
  if (n == null) return "–";
  const s = ["th", "st", "nd", "rd"], v = n % 100;
  return `${n}${s[(v - 20) % 10] ?? s[v] ?? s[0]}`;
};
export const signed = (v: number | null | undefined, d = 1) => (v == null ? "–" : `${v > 0 ? "+" : ""}${v.toFixed(d)}`);
