import type { ImpactRow } from "./types";

export const PCTL_METRICS = ["plus_minus_pg", "naive_on_off", "apm_off", "apm_def", "true_impact"] as const;
export type PctlMetric = (typeof PCTL_METRICS)[number];

/** Within-season percentile (0-100) of each metric among the qualified players that have it. The network
 *  metrics cover everyone. */
export function enrichImpact(rows: ImpactRow[]): ImpactRow[] {
  const sorted = Object.fromEntries(
    PCTL_METRICS.map((m) => [m, rows.map((r) => r[m]).filter((v): v is number => v != null).sort((a, b) => a - b)]),
  ) as Record<PctlMetric, number[]>;
  const rank = (m: PctlMetric, v: number | null | undefined) => {
    const xs = sorted[m];
    if (v == null || xs.length === 0) return null;
    let below = 0, equal = 0;
    for (const x of xs) { if (x < v) below++; else if (x === v) equal++; }
    return Math.round((100 * (below + equal / 2)) / xs.length);
  };
  return rows
    .map((r) => ({ ...r, pctl: Object.fromEntries(PCTL_METRICS.map((m) => [m, rank(m, r[m])])) as Record<PctlMetric, number | null> }))
    .sort((a, b) => (b.true_impact ?? -Infinity) - (a.true_impact ?? -Infinity));
}

export const ordinal = (n: number | null | undefined) => {
  if (n == null) return "–";
  const s = ["th", "st", "nd", "rd"], v = n % 100;
  return `${n}${s[(v - 20) % 10] ?? s[v] ?? s[0]}`;
};
export const signed = (v: number | null | undefined, d = 1) => {
  if (v == null) return "–";
  const text = v.toFixed(d);
  return Number(text) === 0 ? text.replace("-", "") : `${v > 0 ? "+" : ""}${text}`; // never "-0.0"
};

/** A gap inside its own margin of error is noise, so nobody should be named the better player (treats the two errors as independent). */
export const impactGapIsNoise = (a: ImpactRow, b: ImpactRow) =>
  Math.abs((a.true_impact ?? 0) - (b.true_impact ?? 0)) < 1.645 * Math.hypot(a.true_impact_se ?? 0, b.true_impact_se ?? 0);
