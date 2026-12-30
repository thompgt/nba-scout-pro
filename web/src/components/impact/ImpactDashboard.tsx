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
      <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">
        <Stat label="Raw plus-minus / game" value={signed(r.plus_minus_pg)} hint={`${ordinal(r.pctl?.plus_minus_pg)} pctl · no context`} tone="text-slate-300" />
        <Stat label="Offense / 48" value={signed(r.apm_off)} hint={`${ordinal(r.pctl?.apm_off)} pctl · rough split`} tone="text-emerald-300" />
        <Stat label="Defense / 48" value={signed(r.apm_def)} hint={`${ordinal(r.pctl?.apm_def)} pctl · rough split`} tone="text-cyan-300" />
        <Stat label="Estimated impact / 48" value={signed(ti)}
              hint={ti != null && se != null ? `${ordinal(r.pctl?.true_impact)} pctl · range [${signed(ti - 1.645 * se)}, ${signed(ti + 1.645 * se)}]` : undefined} />
      </div>
      <div className="rounded-xl border border-slate-800 bg-slate-950/40 p-4">
        <p className="mb-3 text-sm text-slate-300">
          Season percentile among qualified players.
          {shift != null && (
            <> Adjusting for teammates and opponents moves this player{" "}
              <span className={shift >= 0 ? "text-emerald-300" : "text-rose-300"}>{shift >= 0 ? "up" : "down"} {Math.abs(shift)} percentile points</span>{" "}
              from raw plus-minus.</>
          )}
        </p>
        <ImpactPercentiles series={[{ row: r, color: "#38bdf8" }]} />
      </div>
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
          every node is estimated jointly, so each player&apos;s value is <em>adjusted for his teammates and opponents</em>.
        </p>
      </div>
      <div>
        <h3 className="mb-1 font-semibold text-slate-100">Network adjusted plus-minus (estimated impact)</h3>
        <p>
          Two kinds of equation per team-game: the final margin as the minutes-weighted sum of both rosters&apos; values, and each
          player&apos;s own plus-minus as his value plus the teammates and opponents he was likely on the floor with (shared time
          estimated from minutes). That is about 27,000 equations for about 580 players. Ridge regression with a box-score prior and
          cross-validated strength keeps low-minute players sensible. The offense and defense split is rougher: it leans on box-score stats.
        </p>
      </div>
      <div>
        <h3 className="mb-1 font-semibold text-slate-100">How to read it</h3>
        <p>
          This is a rating, not proof of cause: it describes how margins moved with a player after adjusting for who else played. It can&apos;t
          see injuries, matchups or coaching decisions, and it won&apos;t tell you exactly how a player would fit on another team.
        </p>
        <p className="mt-2 text-slate-400">
          There is no play-by-play yet, so shared floor time is estimated from minutes, and teammates who usually play together are hard to
          separate. In simulated seasons the ranges shown held the true value about 8 times in 10, so the real uncertainty is somewhat wider,
          most of all for the best and worst players. Ratings also move a lot from one season to the next, so treat small gaps between players as ties.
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

      <Card title="Focus player" subtitle="Estimated points of team margin per 48 minutes on court, adjusted for teammates and opponents">
        <Detail r={focus} />
      </Card>

      <div className="grid gap-6 lg:grid-cols-[3fr_2fr]">
        <Card
          title={team ? `${team}: estimated impact` : `Top ${FOREST_ROWS} by estimated impact`}
          subtitle="Players whose bars overlap heavily can't be reliably ranked against each other."
        >
          <ForestPlot rows={forest} focus={focusId} />
        </Card>
        <Card title="Context matters" subtitle="Raw plus-minus vs estimated impact, colored by supporting-cast strength">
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
