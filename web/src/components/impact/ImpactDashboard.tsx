import Image from "next/image";
import { getImpact, getSeasons } from "@/lib/data";
import type { ImpactRow } from "@/lib/types";
import { impactSearchSchema } from "@/lib/validation";
import Card from "../Card";
import ContextScatter from "./ContextScatter";
import ForestPlot from "./ForestPlot";
import ImpactControls from "./ImpactControls";
import ImpactTable from "./ImpactTable";

const DEFAULT_PLAYER = 2544; // LeBron James
const FOREST_ROWS = 25;
/** Prior SD of true player impact (points of margin per game). Plausible effects rarely exceed ~±10. */
const PRIOR_SD = 4;

/** Normal-normal shrinkage: estimate * tau^2 / (tau^2 + se^2). Noisy small-sample estimates move toward 0,
 *  so the leaderboard ranks evidence rather than luck. The SE is the larger of the DML SE and the PSM interval's. */
function shrink(r: ImpactRow): number | null {
  if (r.true_impact == null) return null;
  const psmSe = r.psm_lo != null && r.psm_hi != null ? (r.psm_hi - r.psm_lo) / (2 * 1.645) : 0;
  const se = Math.max(r.dml_se ?? 0, psmSe, 0.5);
  return (r.true_impact * PRIOR_SD ** 2) / (PRIOR_SD ** 2 + se ** 2);
}
const first = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v);
const signed = (v: number | null | undefined, d = 1) => (v == null ? "–" : `${v > 0 ? "+" : ""}${v.toFixed(d)}`);

function Stat({ label, value, hint, tone = "text-slate-100" }: { label: string; value: string; hint?: string; tone?: string }) {
  return (
    <div className="rounded-xl border border-slate-800 bg-slate-950/40 p-3">
      <p className="text-xs text-slate-400">{label}</p>
      <p className={`mt-1 text-2xl font-semibold tabular-nums ${tone}`}>{value}</p>
      {hint && <p className="mt-0.5 text-xs text-slate-500">{hint}</p>}
    </div>
  );
}

function Detail({ r }: { r: ImpactRow }) {
  const adjustment = r.true_impact != null && r.plus_minus_pg != null ? r.true_impact - r.plus_minus_pg : null;
  const agree =
    r.psm_ate != null && r.dml_theta != null && Math.sign(r.psm_ate) === Math.sign(r.dml_theta);
  return (
    <div className="space-y-4">
      <div className="flex items-center gap-4">
        <Image
          src={`https://cdn.nba.com/headshots/nba/latest/260x190/${r.player_id}.png`}
          alt="" width={104} height={76} className="rounded-lg bg-slate-800"
        />
        <div>
          <p className="text-lg font-semibold text-slate-100">{r.player_name}</p>
          <p className="text-sm text-slate-400">
            {r.team_abbreviation} · {r.games_on} games played, {r.games_off} missed · supporting cast {r.cast_pctl?.toFixed(0) ?? "–"}th percentile
          </p>
        </div>
      </div>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
        <Stat label="Raw plus-minus / game" value={signed(r.plus_minus_pg)} hint="on-court, no context" tone="text-slate-300" />
        <Stat label="Naive on/off" value={signed(r.naive_on_off)} hint={`${signed(r.on_margin)} on, ${signed(r.off_margin)} off`} tone="text-slate-300" />
        <Stat label="PSM (ATE)" value={signed(r.psm_ate)} hint={r.psm_lo != null ? `90% [${signed(r.psm_lo)}, ${signed(r.psm_hi)}]` : "not identifiable"} tone="text-amber-300" />
        <Stat label="Double ML (θ)" value={signed(r.dml_theta)} hint={r.dml_se != null ? `90% [${signed(r.dml_lo)}, ${signed(r.dml_hi)}]` : "not identifiable"} tone="text-violet-300" />
        <Stat label="True impact" value={signed(r.true_impact)}
              hint={adjustment != null ? `${signed(adjustment)} vs raw +/- · shrunk ${signed(r.shrunk)}` : undefined} />
      </div>
      {r.identifiable ? (
        <ul className="space-y-1 text-sm text-slate-400">
          <li>
            The two methods {agree ? <span className="text-emerald-300">agree on the sign</span> : <span className="text-rose-300">disagree on the sign</span>}
            {agree ? "." : ", so treat this estimate as fragile."}
          </li>
          <li>
            Covariate balance (max |standardized mean difference|): {r.smd_before?.toFixed(2)} before matching → {" "}
            <span className={r.smd_after != null && r.smd_after < 0.25 ? "text-emerald-300" : "text-amber-300"}>{r.smd_after?.toFixed(2)}</span> after
            {" "}(below 0.25 is usually acceptable). {Math.round((r.psm_matched_share ?? 0) * 100)}% of games found a match inside the caliper.
          </li>
          <li>
            Propensity overlap: {r.overlap_min?.toFixed(2)}–{r.overlap_max?.toFixed(2)}. Values near 0 or 1 mean some games have no comparable counterpart.
          </li>
        </ul>
      ) : (
        <p className="text-sm text-slate-400">
          Not enough missed games to estimate a causal effect (needs at least 5 missed and 10 played). A player who never
          sits has no &quot;without him&quot; games to compare against: availability is good for the team, but bad for identification.
        </p>
      )}
    </div>
  );
}

function Methodology() {
  return (
    <div className="grid gap-6 text-sm leading-relaxed text-slate-300 lg:grid-cols-3">
      <div>
        <h3 className="mb-1 font-semibold text-slate-100">Why not plus-minus?</h3>
        <p>
          Plus-minus credits a player with everything that happens while he is on the floor, including his teammates&apos;
          quality. A star surrounded by a weak or injured cast (or whose co-stars miss games) gets penalised, and a role
          player next to an MVP gets inflated. The question here is causal: <em>how does this team&apos;s margin change when he is
          available, holding the supporting cast, the opponent and the schedule fixed?</em>
        </p>
      </div>
      <div>
        <h3 className="mb-1 font-semibold text-slate-100">Design and features</h3>
        <p>Unit: each team-game of the player&apos;s team. Treatment: he played. Outcome: final team margin. Confounders:</p>
        <ul className="mt-1 list-disc space-y-0.5 pl-5 text-slate-400">
          <li><b className="text-slate-300">Supporting cast</b>: summed season Game Score of the teammates who played, and how many of his top-3 teammates played</li>
          <li><b className="text-slate-300">Opponent</b>: talent of the opponents who played, and the opponent&apos;s leave-one-out average margin</li>
          <li><b className="text-slate-300">Schedule</b>: home/away, rest days, back-to-back, playoffs, point in season</li>
        </ul>
        <p className="mt-1 text-slate-400">Game Score is box-score only, so plus-minus never leaks into the adjustment.</p>
      </div>
      <div>
        <h3 className="mb-1 font-semibold text-slate-100">Two estimators</h3>
        <p>
          <b className="text-amber-300">Propensity score matching</b>: a logistic model of P(plays | X), 1-nearest-neighbour matching on
          the logit with a 0.25 SD caliper in both directions (ATT and ATC, combined into an ATE), 200 bootstrap resamples for
          the interval, and balance checks.
        </p>
        <p className="mt-2">
          <b className="text-violet-300">Double ML</b> (Chernozhukov et al., 2018): a partially linear model with gradient-boosted
          nuisances for E[margin | X] and E[plays | X], 5-fold cross-fitting repeated over 3 splits, and the orthogonal-score
          standard error.
        </p>
        <p className="mt-2 text-slate-400">
          Caveats: about 80 games per season gives wide intervals, and why a player sits (injury, rest, tanking) can still
          confound. Read agreement between the two methods as the signal.
        </p>
      </div>
    </div>
  );
}

export default async function ImpactDashboard({ searchParams }: { searchParams: PageProps<"/impact">["searchParams"] }) {
  const raw = await searchParams;
  const query = impactSearchSchema.parse({ season: first(raw.season), team: first(raw.team), p: first(raw.p) });

  const seasons = await getSeasons();
  const bySeason = await Promise.all(seasons.map(getImpact));
  // default to the season with the most estimable players (a young season has too few missed games)
  const best = seasons[bySeason.reduce((bi, r, i, all) => (r.filter((x) => x.identifiable).length > all[bi].filter((x) => x.identifiable).length ? i : bi), 0)];
  const season = query.season && seasons.includes(query.season) ? query.season : best;
  const rows = (bySeason[seasons.indexOf(season)] ?? [])
    .map((r) => ({ ...r, shrunk: shrink(r) }))
    .sort((a, b) => (b.shrunk ?? -Infinity) - (a.shrunk ?? -Infinity));
  if (rows.length === 0) {
    return (
      <Card title="No impact estimates yet">
        <p className="text-sm text-slate-400">
          Run <code className="font-mono">python -m pipeline gold</code> then <code className="font-mono">python -m pipeline publish</code> to build <code className="font-mono">gold.player_true_impact</code>.
        </p>
      </Card>
    );
  }
  const teams = [...new Set(rows.map((r) => r.team_abbreviation))].sort();
  const team = query.team && teams.includes(query.team) ? query.team : "";
  const byId = new Map(rows.map((r) => [r.player_id, r]));
  const focusId = query.p && byId.has(query.p) ? query.p : byId.has(DEFAULT_PLAYER) ? DEFAULT_PLAYER : rows[0].player_id;
  const focus = byId.get(focusId)!;

  const pool = rows.filter((r) => r.identifiable && (!team || r.team_abbreviation === team));
  const forest = pool.slice(0, FOREST_ROWS);
  if (focus.identifiable && !forest.some((r) => r.player_id === focusId)) forest.push(focus);
  const players = [...rows].sort((a, b) => a.player_name.localeCompare(b.player_name));

  return (
    <div className="space-y-6">
      <ImpactControls seasons={seasons} teams={teams} players={players} season={season} team={team} p={focusId} />

      <Card title="Focus player" subtitle="Effect on his team's per-game margin of him playing, adjusted for teammates, opponent and schedule">
        <Detail r={focus} />
      </Card>

      <div className="grid gap-6 lg:grid-cols-[3fr_2fr]">
        <Card
          title={team ? `${team}: causal impact` : `Top ${FOREST_ROWS} by true impact`}
          subtitle="Ranked by the uncertainty-shrunk estimate, so the top is backed by evidence and not small-sample luck. Overlapping intervals that exclude 0 are the strongest evidence."
        >
          <ForestPlot rows={forest} focus={focusId} />
        </Card>
        <Card title="Context matters" subtitle="Raw plus-minus vs shrunk true impact, colored by supporting-cast strength">
          <ContextScatter rows={rows} focus={focusId} />
        </Card>
      </div>

      <Card title="All qualified players" subtitle="Click a column to sort. Hover the headers for definitions.">
        <ImpactTable rows={team ? rows.filter((r) => r.team_abbreviation === team) : rows} focus={focusId} />
      </Card>

      <Card title="Methodology">
        <Methodology />
      </Card>
    </div>
  );
}
