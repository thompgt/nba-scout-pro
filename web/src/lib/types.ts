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
  percentiles: Record<string, number>;
};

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
