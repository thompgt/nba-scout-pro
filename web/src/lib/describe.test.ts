import assert from "node:assert/strict";
import { test } from "node:test";
import { describe } from "./describe.ts";
import { PERCENTILE_LABELS, type Profile } from "./types.ts";

const profile: Profile = {
  player_id: 1, player_name: "A Player", team_abbreviation: "ATL", season: "2025-26", age: 25, gp: 4, mpg: 6,
  pts_pg: 2, reb_pg: 1, ast_pg: 0, stl_pg: 0, blk_pg: 0, pts_per100: 10, ts_pct: null, usg_pct: 0.1, ast_pct: 0.1,
  net_rating: null, image_url: "", archetype: null, percentiles: null,
};
const all = (v: number | null) => Object.fromEntries(Object.keys(PERCENTILE_LABELS).map((k) => [k, v]));

test("a player with no percentiles is not ranked, rather than ranked 0", () => {
  for (const percentiles of [null, all(null)]) {
    const text = describe({ ...profile, percentiles });
    assert.match(text, /percentiles \(0-100\): not ranked/);
    assert.match(text, /TS% n\/a, USG% 10\.0, net rating n\/a/);
  }
});

test("one missing percentile is n/a, and a real 0 stays 0", () => {
  const text = describe({ ...profile, percentiles: { ...all(0), ts_pct_pctl: null } });
  assert.match(text, /Scoring 0, TS% n\/a, AST% 0/);
});
