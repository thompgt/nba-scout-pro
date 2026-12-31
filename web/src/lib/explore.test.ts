import assert from "node:assert/strict";
import { test } from "node:test";
import { explore, pooled, type ExploreQuery } from "./explore.ts";
import { formatMetric, METRIC_KEYS, type SeasonStats } from "./metrics.ts";

const player = (id: number, over: Partial<SeasonStats>): SeasonStats => ({
  ...Object.fromEntries(METRIC_KEYS.map((k) => [k, 0.2])), player_id: id, player_name: `P${id}`, team_abbreviation: "ATL",
  archetype: "Pure Scorer", gp: 10, poss: 1000, min_total: 300, mpg: 30, fga: 100, ...over,
} as SeasonStats);
const q = (over: Partial<ExploreQuery> = {}): ExploreQuery => ({ m: "pts_per100", by: "player", order: "desc", mpg: 0, fop: "min", ...over });

const rows = [
  player(1, { pts_per100: 30, poss: 1000, fg3_pct: 0.4, three_pt_rate: 0.9 }), // 36 of 90 threes
  player(2, { pts_per100: 10, poss: 3000, fg3_pct: 0.2, three_pt_rate: 0.1, mpg: 12 }), // 2 of 10 threes
  player(3, { pts_per100: 20, team_abbreviation: "BOS", archetype: null, fg3_pct: 1, three_pt_rate: 0.02 }), // 2 of 2 threes
];

test("group averages come from totals, not from averaging the players", () => {
  assert.equal(pooled(rows.slice(0, 2), "pts_per100"), 15); // 600 points on 4000 possessions, not 20
  assert.equal(pooled(rows.slice(0, 2), "fg3_pct")!.toFixed(4), "0.3800"); // 38 of 100, not 30%
  const teams = explore(rows, q({ by: "team" }));
  assert.deepEqual(teams.rows.map((r) => [r.label, r.players, r.value]), [["BOS", 1, 20], ["ATL", 2, 15]]);
  assert.deepEqual(explore(rows, q({ by: "archetype" })).rows.map((r) => r.label), ["Unclassified", "Pure Scorer"]);
});

test("filters combine, and a threshold is in the units on screen", () => {
  assert.deepEqual(explore(rows, q({ team: "ATL" })).rows.map((r) => r.id), ["1", "2"]);
  assert.deepEqual(explore(rows, q({ mpg: 20, order: "asc" })).rows.map((r) => r.id), ["3", "1"]);
  assert.deepEqual(explore(rows, q({ fm: "fg3_pct", fop: "min", fv: 40 })).rows.map((r) => r.id), ["1"]);
  assert.deepEqual(explore(rows, q({ fm: "pts_per100", fop: "max", fv: 20 })).rows.map((r) => r.id), ["3", "2"]);
  assert.deepEqual(explore(rows, q({ arch: "Nope" })), { rows: [], league: 16, matched: 0, tooFewAttempts: 0 });
});

test("a player needs an attempt per game to be ranked on a shooting percentage", () => {
  const r = explore(rows, q({ m: "fg3_pct" }));
  assert.deepEqual(r.rows.map((x) => [x.id, x.pctl]), [["1", 75], ["2", 25]]);
  assert.equal(r.tooFewAttempts, 1);
});

test("missing values are left out rather than ranked as 0", () => {
  const r = explore([...rows, player(4, { pts_per100: null })], q({ order: "asc" }));
  assert.deepEqual(r.rows.map((x) => x.id), ["2", "3", "1"]);
  assert.equal(r.league, 16);
});

test("values are written with their unit and sign, and never as minus zero", () => {
  assert.equal(formatMetric("ts_pct", 0.6123), "61.2%");
  assert.equal(formatMetric("true_impact", 1.26), "+1.3");
  assert.equal(formatMetric("true_impact", -0.04), "0.0");
  assert.equal(formatMetric("true_impact", 0.04), "0.0");
  assert.equal(formatMetric("ts_pct", null), "–");
});
