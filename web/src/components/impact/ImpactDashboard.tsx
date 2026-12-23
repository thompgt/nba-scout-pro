import Image from "next/image";
import { getImpact, getSeasons } from "@/lib/data";
import { enrichImpact, ordinal, signed } from "@/lib/impact";
import type { ImpactRow } from "@/lib/types";
import { impactSearchSchema } from "@/lib/validation";
import Card from "../Card";
import ContextScatter from "./ContextScatter";
import ForestPlot from "./ForestPlot";
import ImpactControls from "./ImpactControls";
import ImpactPercentiles from "./ImpactPercentiles";
import ImpactTable from "./ImpactTable";

const DEFAULT_PLAYER = 2544; // LeBron James
const FOREST_ROWS = 25;
const first = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v);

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
  const shift = r.pctl?.true_impact != null && r.pctl?.plus_minus_pg != null ? r.pctl.true_impact - r.pctl.plus_minus_pg : null;
  const checks = [r.dml_theta, r.psm_ate].filter((v): v is number => v != null);
  const agree = r.true_impact != null && checks.length > 0 && checks.every((v) => Math.sign(v) === Math.sign(r.true_impact!));
  const ti = r.true_impact, se = r.true_impact_se;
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
            {r.team_abbreviation} · {r.games_on} games played, {r.games_off} missed · expected {r.exp_min?.toFixed(0) ?? "–"} min ·
            supporting cast {ordinal(r.cast_pctl != null ? Math.round(r.cast_pctl) : null)} percentile
          </p>
        </div>
      </div>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <Stat label="Raw plus-minus / game" value={signed(r.plus_minus_pg)} hint={`${ordinal(r.pctl?.plus_minus_pg)} pctl · no context`} tone="text-slate-300" />
        <Stat label="Offense / 48" value={signed(r.apm_off)} hint={`${ordinal(r.pctl?.apm_off)} pctl`} tone="text-emerald-300" />
        <Stat label="Defense / 48" value={signed(r.apm_def)} hint={`${ordinal(r.pctl?.apm_def)} pctl`} tone="text-cyan-300" />
        <Stat label="Double ML / 48" value={signed(r.dml_theta)} hint={r.dml_se != null ? `90% [${signed(r.dml_lo)}, ${signed(r.dml_hi)}]` : "not enough missed games"} tone="text-violet-300" />
        <Stat label="Propensity wt. / 48" value={signed(r.psm_ate)} hint={r.psm_lo != null ? `90% [${signed(r.psm_lo)}, ${signed(r.psm_hi)}]` : "not enough missed games"} tone="text-amber-300" />
        <Stat label="True impact / 48" value={signed(ti)}
              hint={ti != null && se != null ? `${ordinal(r.pctl?.true_impact)} pctl · 90% [${signed(ti - 1.645 * se)}, ${signed(ti + 1.645 * se)}]` : undefined} />
      </div>
      <div className="rounded-xl border border-slate-800 bg-slate-950/40 p-4">
        <p className="mb-3 text-sm text-slate-300">
          Season percentile among qualified players.
          {shift != null && (
            <> Holding teammates and opponents constant moves him{" "}
              <span className={shift >= 0 ? "text-emerald-300" : "text-rose-300"}>{shift >= 0 ? "up" : "down"} {Math.abs(shift)} percentile points</span>{" "}
              from raw plus-minus.</>
          )}
        </p>
        <ImpactPercentiles series={[{ row: r, color: "#38bdf8" }]} />
      </div>
      {r.identifiable ? (
        <ul className="space-y-1 text-sm text-slate-400">
          <li>
            Cross-checks {agree ? <span className="text-emerald-300">agree in sign with the network model</span> : <span className="text-rose-300">disagree with the network model</span>}
            {agree ? "." : ": the per-player estimates are noisy (about 80 games), so weigh the network value more."}
          </li>
          <li>
            Propensity weighting balance (max |standardized mean difference| over teammates&apos; availability): {r.smd_before?.toFixed(2)} → {" "}
            <span className={r.smd_after != null && r.smd_after < 0.25 ? "text-emerald-300" : "text-amber-300"}>{r.smd_after?.toFixed(2)}</span>
            {" "}(below 0.25 is good). Effective sample size {Math.round((r.psm_matched_share ?? 0) * 100)}% of games; propensity range {r.overlap_min?.toFixed(2)}–{r.overlap_max?.toFixed(2)}.
          </li>
        </ul>
      ) : (
        <p className="text-sm text-slate-400">
          The cross-checks need a rotation player (≥15 expected minutes) with at least 5 missed and 10 played games. The network
          value does not need any absences, so it covers every player.
        </p>
      )}
    </div>
  );
}

function Methodology() {
  return (
    <div className="grid gap-6 text-sm leading-relaxed text-slate-300 lg:grid-cols-3">
      <div>
        <h3 className="mb-1 font-semibold text-slate-100">The season as a graph</h3>
        <p>
          Players are nodes. Every team-game links each player to his teammates and to the opponents across the court,
          weighted by the minutes they shared. Plus-minus reads one node on its own and credits a player with his neighbours. Here
          every node is estimated jointly, so each player&apos;s value is measured <em>with all teammates and opponents held constant</em>.
        </p>
      </div>
      <div>
        <h3 className="mb-1 font-semibold text-slate-100">Network adjusted plus-minus (true impact)</h3>
        <p>
          Two kinds of equation per team-game: the final margin as the minutes-weighted sum of both rosters&apos; values, and each
          player&apos;s own plus-minus as his value plus the teammates and opponents he was likely on the floor with (shared time
          estimated from minutes). That is about 27,000 equations for about 580 players. Ridge regression with a box-score prior and
          cross-validated strength keeps low-minute players sensible. Offense and defense come from the same network on points scored and allowed.
        </p>
      </div>
      <div>
        <h3 className="mb-1 font-semibold text-slate-100">Causal cross-checks</h3>
        <p>
          <b className="text-violet-300">Double ML</b>: margin against his expected floor share, with each main teammate&apos;s availability,
          opponent talent and schedule as controls (cross-fitted ridge nuisances). <b className="text-amber-300">Propensity weighting</b>:
          P(he plays | each teammate&apos;s availability, opponent, schedule), inverse-probability weighted, with balance checks.
        </p>
        <p className="mt-2 text-slate-400">
          Both use <b>pre-game expected minutes</b> (previous 10 games), so blowouts cannot decide who &quot;played&quot;, and only cover rotation
          players. Limits: no play-by-play, so shared floor time is estimated, not observed, and 80 games make the cross-checks noisy.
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
  // default to the season with the most games behind it (most qualified players)
  const best = seasons[bySeason.reduce((bi, r, i, all) => (r.length > all[bi].length ? i : bi), 0)];
  const season = query.season && seasons.includes(query.season) ? query.season : best;
  const rows = enrichImpact(bySeason[seasons.indexOf(season)] ?? []);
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

  const pool = rows.filter((r) => r.true_impact != null && (!team || r.team_abbreviation === team));
  const forest = pool.slice(0, FOREST_ROWS);
  if (focus.true_impact != null && !forest.some((r) => r.player_id === focusId)) forest.push(focus);
  const players = [...rows].sort((a, b) => a.player_name.localeCompare(b.player_name));

  return (
    <div className="space-y-6">
      <ImpactControls seasons={seasons} teams={teams} players={players} season={season} team={team} p={focusId} />

      <Card title="Focus player" subtitle="Value per 48 minutes on court with every teammate and opponent held constant">
        <Detail r={focus} />
      </Card>

      <div className="grid gap-6 lg:grid-cols-[3fr_2fr]">
        <Card
          title={team ? `${team}: causal impact` : `Top ${FOREST_ROWS} by true impact`}
          subtitle="Ranked by the network estimate. The two cross-checks sit below each player: agreement is the strongest evidence."
        >
          <ForestPlot rows={forest} focus={focusId} />
        </Card>
        <Card title="Context matters" subtitle="Raw plus-minus vs true impact, colored by supporting-cast strength">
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
