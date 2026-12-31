import assert from "node:assert/strict";
import { test } from "node:test";
import { METRIC_KEYS, type SeasonStats } from "./metrics.ts";
import { similarPlayers } from "./similar.ts";

const player = (id: number, over: Partial<SeasonStats> = {}): SeasonStats => ({
  ...Object.fromEntries(METRIC_KEYS.map((k) => [k, 0.2])), player_id: id, player_name: `P${id}`, team_abbreviation: "ATL",
  archetype: null, gp: 20, poss: 1000, min_total: 500, fga: 200, ...over,
} as SeasonStats);

const rows = [
  player(1, { pts_per100: 20, blk_per100: 1 }), player(2, { pts_per100: 21, blk_per100: 1 }),
  player(3, { pts_per100: 40, blk_per100: 1 }), player(4, { pts_per100: 20, blk_per100: 9 }),
  player(5, { pts_per100: 20, blk_per100: 1, ast_pct: null }),
];

test("closest style first, without the player himself or anyone missing a stat", () => {
  const m = similarPlayers(rows, 1);
  assert.equal(m[0].player.player_id, 2);
  assert.deepEqual(m.map((x) => x.player.player_id).sort(), [2, 3, 4]);
  assert.deepEqual(m[0].differences, []);
});

test("differences say how the match differs from the player", () => {
  const byId = new Map(similarPlayers(rows, 1).map((m) => [m.player.player_id, m]));
  assert.deepEqual(byId.get(3)!.differences, ["higher points per 100"]);
  assert.deepEqual(byId.get(4)!.differences, ["higher blocks per 100"]);
});

test("efficiency is not style, and an unknown player has no matches", () => {
  const same = rows.map((r) => (r.player_id === 2 ? { ...r, ts_pct: 0.9 } : r));
  assert.equal(similarPlayers(same, 1)[0].distance, similarPlayers(rows, 1)[0].distance);
  assert.deepEqual(similarPlayers(rows, 99), []);
  assert.deepEqual(similarPlayers(rows, 5), []);
});
