export type PlayerOption = { player_id: number; player_name: string; team_abbreviation: string };

export type Profile = PlayerOption & {
  season: string;
  age: number | null;
  gp: number;
  mpg: number;
  pts_pg: number;
  reb_pg: number;
  ast_pg: number;
  stl_pg: number;
  blk_pg: number;
  pts_per100: number;
  ts_pct: number | null;
  usg_pct: number | null;
  ast_pct: number | null;
  net_rating: number | null;
  image_url: string;
  archetype: string | null;
  /** null: not ranked, because the player is under the games or minutes minimum */
  percentiles: Record<string, number | null> | null;
};

export type ArchetypeWeight = { archetype: string; weight: number };
export type ArchetypePoint = { player_id: number; player_name: string; archetype: string; pc1: number; pc2: number };
export type ShotBin = { bin_x: number; bin_y: number; fga: number; fgm: number };
export type ShotZone = { shot_zone_basic: string; fga: number; fgm: number; fg_pct: number; fga_share: number };

export const PERCENTILE_LABELS: Record<string, string> = {
  pts_per100_pctl: "Scoring",
  ts_pct_pctl: "TS%",
  ast_pct_pctl: "AST%",
  usg_pct_pctl: "USG%",
  oreb_pct_pctl: "OREB%",
  dreb_pct_pctl: "DREB%",
  stl_per100_pctl: "STL/100",
  blk_per100_pctl: "BLK/100",
};

/** gold.player_true_impact (pipeline/impact.py). Values are team points of margin per 48 minutes on court.
 *  apm* = network adjusted plus-minus (adjusted for teammates and opponents) = true_impact,
 *  shown as "estimated impact". The table also has per-player cross-checks (dml_*, psm_*), which the app
 *  leaves out because they are too noisy to read for one player. */
export type ImpactRow = PlayerOption & {
  season: string;
  games_on: number;
  games_off: number;
  exp_min: number | null;
  identifiable: boolean;
  plus_minus_pg: number | null;
  net_rating: number | null;
  on_margin: number | null;
  off_margin: number | null;
  naive_on_off: number | null;
  cast_value: number | null;
  cast_pctl: number | null;
  apm: number | null;
  apm_se: number | null;
  apm_off: number | null;
  apm_def: number | null;
  box_prior: number | null;
  true_impact: number | null;
  true_impact_se: number | null;
  /** season percentiles (0-100), computed in the app */
  pctl?: Partial<Record<"plus_minus_pg" | "naive_on_off" | "apm_off" | "apm_def" | "true_impact", number | null>>;
};
