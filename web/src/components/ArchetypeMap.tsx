"use client";

import { CartesianGrid, Legend, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis, ZAxis } from "recharts";
import type { ArchetypePoint } from "@/lib/types";

const PALETTE = ["#a78bfa", "#34d399", "#fbbf24", "#60a5fa", "#f87171", "#2dd4bf", "#fb923c", "#94a3b8"];

type TooltipProps = { active?: boolean; payload?: { payload: ArchetypePoint }[] };
function PointTooltip({ active, payload }: TooltipProps) {
  if (!active || !payload?.length) return null;
  const p = payload[0].payload;
  return (
    <div className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs">
      <p className="font-medium text-slate-100">{p.player_name}</p>
      <p className="text-slate-400">{p.archetype}</p>
    </div>
  );
}

export default function ArchetypeMap({ points, a, b }: { points: ArchetypePoint[]; a: number; b: number }) {
  const groups = [...new Set(points.map((p) => p.archetype))].sort();
  const pa = points.filter((p) => p.player_id === a);
  const pb = points.filter((p) => p.player_id === b);
  return (
    <div className="h-[28rem]">
      <ResponsiveContainer>
        <ScatterChart margin={{ top: 8, right: 8, bottom: 8, left: 0 }}>
          <CartesianGrid stroke="#1e293b" />
          <XAxis type="number" dataKey="pc1" name="PC1" tick={{ fill: "#64748b", fontSize: 11 }} />
          <YAxis type="number" dataKey="pc2" name="PC2" tick={{ fill: "#64748b", fontSize: 11 }} width={32} />
          <ZAxis range={[28, 28]} />
          <Tooltip content={<PointTooltip />} />
          <Legend wrapperStyle={{ fontSize: 12 }} />
          {groups.map((g, i) => (
            <Scatter key={g} name={g} data={points.filter((p) => p.archetype === g)} fill={PALETTE[i % PALETTE.length]} fillOpacity={0.55} />
          ))}
          <Scatter name={pa[0]?.player_name ?? "Player A"} data={pa} fill="#38bdf8" shape="star" legendType="star" zAxisId={0} />
          <Scatter name={pb[0]?.player_name ?? "Player B"} data={pb} fill="#f472b6" shape="diamond" legendType="diamond" />
        </ScatterChart>
      </ResponsiveContainer>
    </div>
  );
}
