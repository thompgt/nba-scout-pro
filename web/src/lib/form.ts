/** One game from gold.player_game_form: regular season, play-in and playoffs. */
export type GameRow = {
  game_date: string; // YYYY-MM-DD
  matchup: string;
  wl: string | null;
  min: number | null;
  pts: number;
  reb: number;
  ast: number;
  fga: number;
  fta: number;
  plus_minus: number | null;
};

export type FormKey = "pts" | "reb" | "ast" | "ts" | "min" | "plus_minus";
export const FORM_METRICS: { key: FormKey; label: string; digits: number }[] = [
  { key: "pts", label: "Points", digits: 1 },
  { key: "reb", label: "Rebounds", digits: 1 },
  { key: "ast", label: "Assists", digits: 1 },
  { key: "ts", label: "TS%", digits: 1 },
  { key: "min", label: "Minutes", digits: 1 },
  { key: "plus_minus", label: "Plus-minus", digits: 1 },
];

export const WINDOW = 10;
const MIN_GAMES = 5; // a rolling line over fewer games is mostly noise

/** Average over some games. TS% comes from the totals, so a 2-shot night does not count as much as a 20-shot one. */
export function formAverage(games: GameRow[], key: FormKey): number | null {
  if (key === "ts") {
    const attempts = games.reduce((s, g) => s + g.fga + 0.44 * g.fta, 0);
    return attempts > 0 ? (100 * games.reduce((s, g) => s + g.pts, 0)) / (2 * attempts) : null;
  }
  const values = games.map((g) => g[key]).filter((v): v is number => v != null);
  return values.length ? values.reduce((s, v) => s + v, 0) / values.length : null;
}

export type FormPoint = { date: string; matchup: string; wl: string | null; value: number | null; rolling: number | null };

/** Each game with the average of the last 10 games up to and including it. The published `*_l10` columns leave the
 *  game itself out, because they are model inputs; a reader expects "last 10" to include last night. */
export function formSeries(games: GameRow[], key: FormKey): FormPoint[] {
  return games.map((g, i) => ({
    date: g.game_date,
    matchup: g.matchup,
    wl: g.wl,
    value: formAverage([g], key),
    rolling: i + 1 >= MIN_GAMES ? formAverage(games.slice(Math.max(0, i + 1 - WINDOW), i + 1), key) : null,
  }));
}

export type FormSummary = { key: FormKey; label: string; digits: number; recent: number | null; season: number | null }[];

/** Last 10 games against the whole season; null when there are too few games for the two to differ meaningfully. */
export function formSummary(games: GameRow[]): FormSummary | null {
  if (games.length < WINDOW + MIN_GAMES) return null;
  return FORM_METRICS.map((m) => ({
    ...m,
    recent: formAverage(games.slice(-WINDOW), m.key),
    season: formAverage(games, m.key),
  }));
}
