import assert from "node:assert/strict";
import { test } from "node:test";
import { formAverage, formSeries, formSummary, type GameRow } from "./form.ts";

const game = (i: number, over: Partial<GameRow> = {}): GameRow => ({
  game_date: `2026-11-${String(i + 1).padStart(2, "0")}`, matchup: "DEN @ OKC", wl: "W", min: 30, pts: i, reb: 5, ast: 5,
  fga: 10, fta: 0, plus_minus: 0, ...over,
});

test("the rolling line covers the last 10 games including the current one, and starts at game 5", () => {
  const s = formSeries(Array.from({ length: 12 }, (_, i) => game(i)), "pts");
  assert.deepEqual(s.slice(0, 4).map((p) => p.rolling), [null, null, null, null]);
  assert.equal(s[4].rolling, 2); // 0..4
  assert.equal(s[11].rolling, 6.5); // 2..11
  assert.equal(s[11].value, 11);
});

test("TS% uses totals, not the average of each game's percentage", () => {
  const games = [game(0, { pts: 4, fga: 2 }), game(1, { pts: 20, fga: 20 })]; // 100% and 50%
  assert.equal(formAverage(games, "ts")!.toFixed(2), "54.55"); // 24 / 44, not 75
  assert.equal(formAverage([game(0, { pts: 0, fga: 0 })], "ts"), null);
});

test("missing values are skipped, and short seasons get no summary", () => {
  assert.equal(formAverage([game(0, { plus_minus: null }), game(1, { plus_minus: 4 })], "plus_minus"), 4);
  assert.equal(formSummary(Array.from({ length: 14 }, (_, i) => game(i))), null);
  const s = formSummary(Array.from({ length: 15 }, (_, i) => game(i)))!;
  assert.deepEqual([s[0].recent, s[0].season], [9.5, 7]);
});
