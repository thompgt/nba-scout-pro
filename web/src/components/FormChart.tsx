"use client";

import { useMemo, useState } from "react";
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { FORM_METRICS, formSeries, formSummary, WINDOW, type FormKey, type FormPoint, type GameRow } from "@/lib/form";

const A = "#38bdf8";
const B = "#f472b6";

type Row = { t: number; a?: FormPoint; b?: FormPoint };
type Named = { name: string; games: GameRow[] };

const day = (t: number) => new Date(t).toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" });
const show = (v: number | null | undefined, key: FormKey) =>
  v == null ? "–" : `${key === "plus_minus" && v > 0 ? "+" : ""}${v.toFixed(1)}${key === "ts" ? "%" : ""}`;

function GameTooltip({ active, payload, metric, nameA, nameB }: {
  active?: boolean; payload?: readonly { payload?: Row }[]; metric: FormKey; nameA: string; nameB: string;
}) {
  const row = payload?.[0]?.payload;
  if (!active || !row) return null;
  return (
    <div className="space-y-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs">
      <p className="text-slate-400">{day(row.t)}</p>
      {([[row.a, nameA, A], [row.b, nameB, B]] as const).map(([p, name, color]) => p && (
        <div key={name} className="border-l-2 pl-2" style={{ borderColor: color }}>
          <p className="text-slate-300">{name} <span className="text-slate-500">{p.matchup} {p.wl}</span></p>
          <p className="tabular-nums text-slate-100">
            <span className="font-semibold">{show(p.value, metric)}</span>
            <span className="text-slate-400"> this game · {show(p.rolling, metric)} last {WINDOW}</span>
          </p>
        </div>
      ))}
    </div>
  );
}

function Summary({ a, b }: { a: Named; b: Named }) {
  const sides = [{ ...a, color: A, form: formSummary(a.games) }, { ...b, color: B, form: formSummary(b.games) }];
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <caption className="mb-2 text-left text-xs text-slate-400">Last {WINDOW} games, with the change from the full-season average</caption>
        <thead className="text-xs text-slate-400">
          <tr>
            <th className="py-1.5 pr-3 text-left font-medium">Player</th>
            {FORM_METRICS.map((m) => <th key={m.key} className="px-2 py-1.5 text-right font-medium">{m.label}</th>)}
          </tr>
        </thead>
        <tbody>
          {sides.map((s) => (
            <tr key={s.color} className="border-t border-slate-800">
              <td className="whitespace-nowrap py-1.5 pr-3 text-slate-200">
                <span className="mr-2 inline-block h-2.5 w-2.5 rounded-full" style={{ background: s.color }} aria-hidden />{s.name}
              </td>
              {s.form ? s.form.map((m) => (
                <td key={m.key} className="whitespace-nowrap px-2 py-1.5 text-right tabular-nums text-slate-100">
                  {show(m.recent, m.key)}{" "}
                  {m.recent != null && m.season != null && (
                    <span className="text-xs text-slate-400">
                      ({m.recent >= m.season ? "+" : "−"}{Math.abs(m.recent - m.season).toFixed(m.digits)})
                    </span>
                  )}
                </td>
              )) : (
                <td colSpan={FORM_METRICS.length} className="px-2 py-1.5 text-right text-xs text-slate-400">
                  Too few games ({s.games.length}) to separate recent form from the season
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Game by game for both players: a dot per game and a rolling 10-game line, on one time axis. */
export default function FormChart({ a, b }: { a: Named; b: Named }) {
  const [metric, setMetric] = useState<FormKey>("pts");
  const rows = useMemo(() => {
    const byDay = new Map<number, Row>();
    for (const [side, games] of [["a", a.games], ["b", b.games]] as const) {
      for (const p of formSeries(games, metric)) {
        const t = Date.parse(p.date);
        byDay.set(t, { ...(byDay.get(t) ?? { t }), [side]: p });
      }
    }
    return [...byDay.values()].sort((x, y) => x.t - y.t);
  }, [a.games, b.games, metric]);

  if (rows.length === 0) return <p className="text-sm text-slate-400">No games for these players in this season.</p>;
  const label = FORM_METRICS.find((m) => m.key === metric)!.label;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap rounded-lg border border-slate-700 p-0.5 text-xs" role="group" aria-label="Form metric">
          {FORM_METRICS.map((m) => (
            <button
              key={m.key} type="button" onClick={() => setMetric(m.key)} aria-pressed={metric === m.key}
              className={`rounded-md px-3 py-1 ${metric === m.key ? "bg-slate-700 text-white" : "text-slate-400 hover:text-slate-200"}`}
            >
              {m.label}
            </button>
          ))}
        </div>
        <div className="flex flex-wrap gap-4 text-xs text-slate-300">
          {[[a.name, A], [b.name, B]].map(([name, color]) => (
            <span key={color} className="flex items-center gap-1.5">
              <span className="h-0.5 w-4" style={{ background: color }} aria-hidden /> {name}
            </span>
          ))}
        </div>
      </div>
      <div className="h-72" role="img" aria-label={`${label} by game for ${a.name} and ${b.name}, with rolling ${WINDOW}-game averages`}>
        <ResponsiveContainer>
          <LineChart data={rows} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
            <CartesianGrid stroke="#1e293b" vertical={false} />
            <XAxis dataKey="t" type="number" scale="time" domain={["dataMin", "dataMax"]} tickFormatter={day} minTickGap={40}
                   tick={{ fill: "#94a3b8", fontSize: 12 }} axisLine={false} tickLine={false} />
            <YAxis tick={{ fill: "#94a3b8", fontSize: 12 }} axisLine={false} tickLine={false} width={40}
                   tickFormatter={(v: number) => `${v}${metric === "ts" ? "%" : ""}`} />
            {metric === "plus_minus" && <ReferenceLine y={0} stroke="#475569" />}
            <Tooltip cursor={{ stroke: "#475569" }} content={(p) => (
              <GameTooltip active={p.active} payload={p.payload as readonly { payload?: Row }[]} metric={metric} nameA={a.name} nameB={b.name} />
            )} />
            {([["a", A], ["b", B]] as const).flatMap(([side, color]) => [
              <Line key={`${side}-game`} dataKey={(r: Row) => r[side]?.value ?? null} stroke="none" isAnimationActive={false}
                    dot={{ r: 2.5, fill: color, fillOpacity: 0.4, stroke: "none" }} activeDot={{ r: 5, fill: color, stroke: "#0f172a" }} />,
              <Line key={`${side}-rolling`} dataKey={(r: Row) => r[side]?.rolling ?? null} stroke={color} strokeWidth={2}
                    dot={false} activeDot={false} connectNulls isAnimationActive={false} />,
            ])}
          </LineChart>
        </ResponsiveContainer>
      </div>
      <Summary a={a} b={b} />
    </div>
  );
}
