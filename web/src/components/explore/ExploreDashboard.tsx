import Link from "next/link";
import { getSeasons, getSeasonStats } from "@/lib/data";
import { defaultOrder, explore, type ExploreRow } from "@/lib/explore";
import { ordinal } from "@/lib/impact";
import { formatMetric, METRICS, metric, type MetricKey } from "@/lib/metrics";
import { exploreSearchSchema } from "@/lib/validation";
import Card from "../Card";
import ExploreControls from "./ExploreControls";
import { exploreHref, type ExploreState } from "./href";

const first = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v);
const cell = "px-3 py-1.5 text-right tabular-nums";

/** Where a value sits between the lowest and highest rows shown, with the league average marked. A dot and not a bar:
 *  bars must start at zero, which would flatten metrics such as shooting percentages. */
function Strip({ value, min, max, league }: { value: number; min: number; max: number; league: number | null }) {
  const at = (v: number) => `${max > min ? (100 * (v - min)) / (max - min) : 50}%`;
  return (
    <div className="relative mx-2 h-4 min-w-24" aria-hidden>
      <div className="absolute inset-x-0 top-1/2 h-px bg-slate-700" />
      {league != null && <div className="absolute inset-y-0 w-px bg-slate-400" style={{ left: at(league) }} />}
      <div className="absolute top-1/2 h-2.5 w-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-sky-400 ring-2 ring-slate-900" style={{ left: at(value) }} />
    </div>
  );
}

function Results({ rows, league, state, fm }: { rows: ExploreRow[]; league: number | null; state: ExploreState; fm?: MetricKey }) {
  const players = state.by === "player";
  const values = [...rows.map((r) => r.value), ...(league == null ? [] : [league])];
  const [min, max] = [Math.min(...values), Math.max(...values)];
  return (
    <div className="max-h-[40rem] overflow-auto rounded-lg border border-slate-800">
      <table className="w-full text-sm">
        <thead className="sticky top-0 z-10 bg-slate-900 text-xs text-slate-400">
          <tr>
            <th className="px-3 py-2 text-right font-medium">#</th>
            <th className="px-3 py-2 text-left font-medium">{players ? "Player" : state.by === "team" ? "Team" : "Archetype"}</th>
            {players ? (
              <>
                <th className="hidden px-3 py-2 text-left font-medium md:table-cell">Archetype</th>
                <th className="hidden px-3 py-2 text-right font-medium sm:table-cell">Min/game</th>
              </>
            ) : <th className="px-3 py-2 text-right font-medium">Players</th>}
            {fm && <th className="hidden px-3 py-2 text-right font-medium sm:table-cell">{METRICS[fm].label}</th>}
            <th className="px-3 py-2 text-right font-medium text-slate-200">{METRICS[state.m].label}</th>
            <th className="hidden w-1/4 px-3 py-2 text-left font-medium sm:table-cell">Lowest to highest, line = league</th>
            {players && <th className="hidden px-3 py-2 text-right font-medium sm:table-cell">Percentile</th>}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={r.id} className="border-t border-slate-800">
              <td className={`${cell} text-slate-500`}>{i + 1}</td>
              <td className="px-3 py-1.5 text-slate-200">
                {r.player ? (
                  <>
                    <Link className="hover:text-sky-300 hover:underline" href={`/?season=${state.season}&a=${r.id}`}>{r.label}</Link>{" "}
                    <span className="text-xs text-slate-500">{r.player.team_abbreviation}</span>
                  </>
                ) : r.label === "Unclassified" ? r.label : (
                  <Link className="hover:text-sky-300 hover:underline" title="Show these players"
                        href={exploreHref({ ...state, by: "player", [state.by === "team" ? "team" : "arch"]: r.label })}>{r.label}</Link>
                )}
              </td>
              {r.player ? (
                <>
                  <td className="hidden whitespace-nowrap px-3 py-1.5 text-slate-400 md:table-cell">{r.player.archetype ?? "–"}</td>
                  <td className={`${cell} hidden text-slate-400 sm:table-cell`}>{r.player.mpg?.toFixed(1) ?? "–"}</td>
                </>
              ) : <td className={`${cell} text-slate-400`}>{r.players}</td>}
              {fm && <td className={`${cell} hidden text-slate-400 sm:table-cell`}>{formatMetric(fm, r.player?.[fm])}</td>}
              <td className={`${cell} font-semibold text-slate-100`}>{formatMetric(state.m, r.value)}</td>
              <td className="hidden px-3 py-1.5 sm:table-cell"><Strip value={r.value} min={min} max={max} league={league} /></td>
              {players && <td className={`${cell} hidden text-slate-400 sm:table-cell`}>{ordinal(r.pctl)}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default async function ExploreDashboard({ searchParams }: { searchParams: PageProps<"/explore">["searchParams"] }) {
  const raw = await searchParams;
  const q = exploreSearchSchema.parse(Object.fromEntries(Object.entries(raw).map(([k, v]) => [k, first(v)])));
  const seasons = await getSeasons();
  if (seasons.length === 0) return <Card title="No data yet" />;
  const season = q.season && seasons.includes(q.season) ? q.season : seasons[0];
  const all = await getSeasonStats(season);
  const teams = [...new Set(all.map((r) => r.team_abbreviation))].sort();
  const archetypes = [...new Set(all.flatMap((r) => r.archetype ?? []))].sort();
  const state = {
    ...q, season, order: q.order ?? defaultOrder(q.m),
    team: q.team && teams.includes(q.team) ? q.team : undefined,
    arch: q.arch && archetypes.includes(q.arch) ? q.arch : undefined, // names can differ between seasons
  };
  const { rows, league, matched, tooFewAttempts } = explore(all, state);
  const { label, help, weight } = metric(state.m);
  const showFilter = state.by === "player" && state.fm && state.fv != null && state.fm !== state.m ? state.fm : undefined;

  return (
    <div className="space-y-6">
      <ExploreControls state={state} seasons={seasons} teams={teams} archetypes={archetypes} />
      <Card title={state.by === "player" ? label : `${label} by ${state.by}`} subtitle={help}>
        <p className="mb-3 text-sm text-slate-300">
          {matched} of {all.length} ranked players match. League average: <span className="font-semibold text-slate-100">{formatMetric(state.m, league)}</span>.
          {tooFewAttempts > 0 && ` ${tooFewAttempts} left out for averaging under one attempt a game.`}
        </p>
        {rows.length > 0 ? <Results rows={rows} league={league} state={state} fm={showFilter} />
          : <p className="py-8 text-center text-sm text-slate-400">No players match these filters. Try removing one.</p>}
        <p className="mt-3 text-xs text-slate-500">
          Covers players with at least 10 games and 10 minutes a game. A player traded mid-season counts, with the whole season, for the latest team.
          {state.by !== "player" && ` Averages are weighted by ${WEIGHT_TEXT[weight]}, so regulars count more than reserves.`}
        </p>
      </Card>
    </div>
  );
}

const WEIGHT_TEXT: Record<ReturnType<typeof metric>["weight"], string> = {
  gp: "games played", poss: "possessions on court", min_total: "minutes played", fga: "shots taken",
  shots: "shots and free throws taken", threes: "threes taken", freethrows: "free throws taken",
};
