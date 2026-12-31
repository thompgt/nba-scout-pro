"use client";

import { CartesianGrid, ReferenceLine, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis, ZAxis } from "recharts";
import { ordinal } from "@/lib/impact";
import type { ImpactRow } from "@/lib/types";

type Point = ImpactRow & { x: number; y: number };
type TooltipProps = { active?: boolean; payload?: { payload: Point }[] };

function PointTooltip({ active, payload }: TooltipProps) {
  if (!active || !payload?.length) return null;
  const p = payload[0].payload;
  return (
    <div className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs">
      <p className="font-medium text-slate-100">{p.player_name} <span className="text-slate-500">{p.team_abbreviation}</span></p>
      <p className="text-slate-400">Raw +/- per game: {p.x.toFixed(1)}</p>
      <p className="text-slate-400">Estimated impact (per 48): {p.y.toFixed(1)}</p>
      <p className="text-slate-400">Supporting cast: {p.cast_pctl == null ? "n/a" : `${ordinal(Math.round(p.cast_pctl))} pctl`}</p>
    </div>
  );
}

/** Raw plus-minus (what the box score credits) against the context-adjusted estimate. Points are
 *  colored by supporting-cast strength: weak casts (warm) tend to sit above the diagonal. */
export default function ContextScatter({ rows, focus }: { rows: ImpactRow[]; focus: number }) {
  const points: Point[] = rows
    .filter((r) => r.plus_minus_pg != null && r.true_impact != null)
    .map((r) => ({ ...r, x: r.plus_minus_pg!, y: r.true_impact! }));
  const weak = points.filter((p) => (p.cast_pctl ?? 50) < 33);
  const mid = points.filter((p) => (p.cast_pctl ?? 50) >= 33 && (p.cast_pctl ?? 50) < 67);
  const strong = points.filter((p) => (p.cast_pctl ?? 50) >= 67);
  const me = points.filter((p) => p.player_id === focus);
  return (
    <div>
      <div className="h-80">
        <ResponsiveContainer>
          <ScatterChart margin={{ top: 8, right: 12, bottom: 20, left: 0 }}>
            <CartesianGrid stroke="#1e293b" />
            <XAxis type="number" dataKey="x" name="Raw +/-" tick={{ fill: "#64748b", fontSize: 11 }}
                   label={{ value: "Raw plus-minus per game", position: "insideBottom", offset: -12, fill: "#64748b", fontSize: 11 }} />
            <YAxis type="number" dataKey="y" name="Estimated impact" tick={{ fill: "#64748b", fontSize: 11 }} width={36} />
            <ZAxis range={[30, 30]} />
            <ReferenceLine y={0} stroke="#475569" />
            <ReferenceLine x={0} stroke="#475569" />
            <ReferenceLine segment={[{ x: -15, y: -15 }, { x: 15, y: 15 }]} stroke="#475569" strokeDasharray="4 3" ifOverflow="hidden" />
            <Tooltip content={<PointTooltip />} />
            <Scatter name="Weak cast" data={weak} fill="#fb923c" fillOpacity={0.7} />
            <Scatter name="Average cast" data={mid} fill="#94a3b8" fillOpacity={0.6} />
            <Scatter name="Strong cast" data={strong} fill="#2dd4bf" fillOpacity={0.7} />
            <Scatter name="Focus" data={me} fill="#38bdf8" shape="star" />
          </ScatterChart>
        </ResponsiveContainer>
      </div>
      <div className="mt-1 flex flex-wrap gap-4 text-xs text-slate-400">
        <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full bg-[#fb923c]" /> Weak supporting cast (bottom third)</span>
        <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full bg-[#94a3b8]" /> Middle third</span>
        <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full bg-[#2dd4bf]" /> Strong supporting cast (top third)</span>
        <span>dashed = no adjustment</span>
      </div>
    </div>
  );
}
