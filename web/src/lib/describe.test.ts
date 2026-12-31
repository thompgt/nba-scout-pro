import assert from "node:assert/strict";
import { test } from "node:test";
import { describe, describeComparison, type Evidence } from "./describe.ts";
import { PERCENTILE_LABELS, type ImpactRow, type Profile } from "./types.ts";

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
    assert.match(text, /True shooting n\/a, usage 10\.0%, net rating n\/a/);
  }
});

test("one missing percentile is n/a, and a real 0 stays 0", () => {
  const text = describe({ ...profile, percentiles: { ...all(0), ts_pct_pctl: null } });
  assert.match(text, /Scoring 0, TS% n\/a, AST% 0/);
});

const impact = (true_impact: number, se: number) => ({
  ...profile, true_impact, true_impact_se: se, apm_off: 1, apm_def: -0.5, plus_minus_pg: 2, pctl: { true_impact: 91, plus_minus_pg: 80 },
}) as unknown as ImpactRow;
const evidence: Evidence = {
  impact: impact(3, 1),
  mix: [{ archetype: "Pure Scorer", weight: 0.7 }, { archetype: "Floor General", weight: 0.28 }, { archetype: "Glass Cleaner", weight: 0.02 }],
  zones: [{ shot_zone_basic: "Mid-Range", fga: 40, fgm: 20, fg_pct: 0.5, fga_share: 0.4 }, { shot_zone_basic: "Backcourt", fga: 2, fgm: 0, fg_pct: 0, fga_share: 0.02 }],
  games: [],
};

test("evidence adds impact with its range, style blend, shot zones and form", () => {
  const text = describe(profile, evidence);
  assert.match(text, /\+3\.0 \(91st percentile, likely range \+1\.4 to \+4\.6\)/);
  assert.match(text, /Style blend: Pure Scorer 70%, Floor General 28%\n/);
  assert.match(text, /Shot zones: Mid-Range 40\.0% of shots, made 50\.0% \(only 40 shots\)\n/);
  assert.match(text, /Recent form: too few games to judge/);
});

test("missing evidence is said to be missing", () => {
  const text = describe(profile, { mix: [], zones: [], games: [] });
  assert.match(text, /Style blend: not available\n- Shot zones: not available\n- Estimated impact: not available/);
});

test("the comparison names an impact leader only when the gap beats the margin of error", () => {
  const other = { ...profile, player_name: "B Player" };
  const say = (b: ImpactRow) => describeComparison(profile, other, evidence, { ...evidence, impact: b });
  assert.match(say(impact(2, 1)), /too close to call/);
  assert.match(say(impact(9, 1)), /B Player rates higher/);
  assert.match(say(impact(2, 1)), /Style overlap: 100%/);
  assert.equal(describeComparison(profile, other, { mix: [], zones: [], games: [] }, { mix: [], zones: [], games: [] }), "");
});
