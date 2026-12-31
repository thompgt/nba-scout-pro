import { METRICS, metric, toDisplay, weightOf, type MetricKey, type SeasonStats } from "./metrics.ts";

export type GroupBy = "player" | "team" | "archetype";
export type ExploreQuery = {
  m: MetricKey;
  by: GroupBy;
  order: "desc" | "asc";
  team?: string;
  arch?: string;
  mpg: number;
  /** optional second condition, with the value in display units (36 means 36%) */
  fm?: MetricKey;
  fop: "min" | "max";
  fv?: number;
};
export type ExploreRow = { id: string; label: string; players: number; value: number; pctl: number | null; player?: SeasonStats };
export type ExploreResult = { rows: ExploreRow[]; league: number | null; matched: number; tooFewAttempts: number };

export const defaultOrder = (m: MetricKey) => (metric(m).lowFirst ? "asc" : "desc");

/** Average for a group: the sum of value x weight over the sum of weights, which equals total makes over total attempts. */
export function pooled(rows: SeasonStats[], m: MetricKey): number | null {
  let total = 0, weight = 0;
  for (const r of rows) {
    const v = r[m], w = weightOf(r, METRICS[m].weight);
    if (v == null || w <= 0) continue;
    total += v * w;
    weight += w;
  }
  return weight > 0 ? total / weight : null;
}

/** Three-point and free throw percentages mean nothing on a handful of tries, so ranking a player needs one per game. */
const enoughAttempts = (r: SeasonStats, m: MetricKey) =>
  !["threes", "freethrows"].includes(METRICS[m].weight) || weightOf(r, METRICS[m].weight) >= (r.gp ?? 0);

export function explore(all: SeasonStats[], q: ExploreQuery): ExploreResult {
  const matches = all.filter((r) => {
    if (q.team && r.team_abbreviation !== q.team) return false;
    if (q.arch && r.archetype !== q.arch) return false;
    if ((r.mpg ?? 0) < q.mpg) return false;
    if (q.fm && q.fv != null) {
      const v = r[q.fm];
      if (v == null || !enoughAttempts(r, q.fm)) return false;
      const shown = Number(toDisplay(q.fm, v).toFixed(1)); // compare what the reader sees, so "at least 36.0" keeps 36.0
      if (q.fop === "min" ? shown < q.fv : shown > q.fv) return false;
    }
    return true;
  });

  let rows: ExploreRow[];
  let tooFewAttempts = 0;
  if (q.by === "player") {
    const ranked = all.filter((r) => r[q.m] != null && enoughAttempts(r, q.m)).map((r) => r[q.m]!);
    const usable = matches.filter((r) => enoughAttempts(r, q.m));
    tooFewAttempts = matches.length - usable.length;
    rows = usable.filter((r) => r[q.m] != null).map((r) => {
      const v = r[q.m]!;
      const below = ranked.filter((x) => x < v).length, equal = ranked.filter((x) => x === v).length;
      return { id: String(r.player_id), label: r.player_name, players: 1, value: v,
               pctl: Math.round((100 * (below + equal / 2)) / ranked.length), player: r };
    });
  } else {
    const groups = new Map<string, SeasonStats[]>();
    for (const r of matches) {
      const key = q.by === "team" ? r.team_abbreviation : r.archetype ?? "Unclassified";
      groups.set(key, [...(groups.get(key) ?? []), r]);
    }
    rows = [...groups].flatMap(([label, rs]) => {
      const value = pooled(rs, q.m);
      return value == null ? [] : [{ id: label, label, players: rs.length, value, pctl: null }];
    });
  }
  const dir = q.order === "asc" ? 1 : -1;
  rows.sort((a, b) => (a.value - b.value) * dir || a.label.localeCompare(b.label));
  return { rows, league: pooled(all, q.m), matched: matches.length, tooFewAttempts };
}
