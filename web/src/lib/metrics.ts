import type { PlayerOption } from "./types";

/** One qualified player's season: every metric the explorer and the similar-players search can use. */
export type SeasonStats = PlayerOption & Record<MetricKey | StatOnly, number | null> & { archetype: string | null };
type StatOnly = "gp" | "poss" | "min_total" | "fga";

type Weight = "gp" | "poss" | "min_total" | "fga" | "shots" | "threes" | "freethrows";
type Metric = {
  label: string;
  group: string;
  help: string;
  /** what a group's average is weighted by, so that rates come from totals and not from averaging percentages */
  weight: Weight;
  format: "number" | "percent" | "signed";
  lowFirst?: boolean;
};

/** The only metrics the explorer accepts. Each is defined once, here. */
export const METRICS = {
  pts_pg: { label: "Points per game", group: "Scoring", help: "Points per game", weight: "gp", format: "number" },
  pts_per100: { label: "Points per 100", group: "Scoring", help: "Points per 100 team possessions on court", weight: "poss", format: "number" },
  usg_pct: { label: "Usage %", group: "Scoring", help: "Share of the team's plays the player finishes while on court", weight: "poss", format: "percent" },
  ts_pct: { label: "True shooting %", group: "Shooting", help: "Scoring efficiency, counting threes and free throws", weight: "shots", format: "percent" },
  efg_pct: { label: "Effective FG %", group: "Shooting", help: "Field goal percentage with threes worth 1.5 times as much", weight: "fga", format: "percent" },
  fg3_pct: { label: "Three-point %", group: "Shooting", help: "Threes made out of threes taken", weight: "threes", format: "percent" },
  ft_pct: { label: "Free throw %", group: "Shooting", help: "Free throws made out of free throws taken", weight: "freethrows", format: "percent" },
  three_pt_rate: { label: "Three-point rate", group: "Shooting", help: "Share of shots taken from three", weight: "fga", format: "percent" },
  ft_rate: { label: "Free throw rate", group: "Shooting", help: "Free throws taken per 100 shots", weight: "fga", format: "percent" },
  ast_pg: { label: "Assists per game", group: "Playmaking", help: "Assists per game", weight: "gp", format: "number" },
  ast_pct: { label: "Assist %", group: "Playmaking", help: "Share of teammates' baskets the player assists while on court", weight: "poss", format: "percent" },
  tov_per100: { label: "Turnovers per 100", group: "Playmaking", help: "Turnovers per 100 team possessions on court", weight: "poss", format: "number", lowFirst: true },
  reb_pg: { label: "Rebounds per game", group: "Rebounding", help: "Rebounds per game", weight: "gp", format: "number" },
  oreb_pct: { label: "Offensive rebound %", group: "Rebounding", help: "Share of available offensive rebounds taken while on court", weight: "poss", format: "percent" },
  dreb_pct: { label: "Defensive rebound %", group: "Rebounding", help: "Share of available defensive rebounds taken while on court", weight: "poss", format: "percent" },
  stl_per100: { label: "Steals per 100", group: "Defense", help: "Steals per 100 team possessions on court", weight: "poss", format: "number" },
  blk_per100: { label: "Blocks per 100", group: "Defense", help: "Blocks per 100 team possessions on court", weight: "poss", format: "number" },
  true_impact: { label: "Estimated impact", group: "Impact", help: "Team margin per 48 minutes, adjusted for teammates and opponents. Small gaps are ties.", weight: "min_total", format: "signed" },
  apm_off: { label: "Offensive impact", group: "Impact", help: "Offensive part of estimated impact (rough split)", weight: "min_total", format: "signed" },
  apm_def: { label: "Defensive impact", group: "Impact", help: "Defensive part of estimated impact (rough split, positive is good)", weight: "min_total", format: "signed" },
  net_rating: { label: "Net rating", group: "Impact", help: "Team margin per 100 possessions with the player on court, not adjusted for anything", weight: "poss", format: "signed" },
  mpg: { label: "Minutes per game", group: "Role", help: "Minutes per game", weight: "gp", format: "number" },
} as const satisfies Record<string, Metric>;

export type MetricKey = keyof typeof METRICS;
export const METRIC_KEYS = Object.keys(METRICS) as [MetricKey, ...MetricKey[]];
export const metric = (key: MetricKey): Metric => METRICS[key];

/** Metrics are stored as fractions but shown, and typed into the filter, as percentages. */
export const toDisplay = (key: MetricKey, v: number) => (metric(key).format === "percent" ? v * 100 : v);

export function formatMetric(key: MetricKey, v: number | null | undefined): string {
  if (v == null) return "–";
  const { format } = metric(key);
  const text = toDisplay(key, v).toFixed(1).replace(/^-0\.0$/, "0.0");
  return `${format === "signed" && Number(text) > 0 ? "+" : ""}${text}${format === "percent" ? "%" : ""}`;
}

export function weightOf(r: SeasonStats, w: Weight): number {
  const fga = r.fga ?? 0;
  switch (w) {
    case "shots": return fga * (1 + 0.44 * (r.ft_rate ?? 0)); // true shooting attempts
    case "threes": return fga * (r.three_pt_rate ?? 0);
    case "freethrows": return fga * (r.ft_rate ?? 0);
    default: return r[w] ?? 0;
  }
}
