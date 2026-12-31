"use client";

import { Legend, PolarAngleAxis, PolarGrid, PolarRadiusAxis, Radar, RadarChart, ResponsiveContainer, Tooltip } from "recharts";
import { ordinal } from "@/lib/impact";
import { PERCENTILE_LABELS, type Profile } from "@/lib/types";

export default function PercentileRadar({ a, b }: { a: Profile; b: Profile }) {
  const data = Object.entries(PERCENTILE_LABELS).map(([key, label]) => ({
    metric: label,
    A: a.percentiles?.[key] ?? null, // null leaves a gap; 0 would claim the player ranks last
    B: b.percentiles?.[key] ?? null,
  }));
  const missing = [[a, "A"] as const, [b, "B"] as const].flatMap(([p, side]) => {
    const labels = data.filter((d) => d[side] == null).map((d) => d.metric);
    if (labels.length === 0) return [];
    return `${p.player_name} has no ranking for ${labels.length === data.length ? "any of these" : labels.join(", ")}.`;
  });
  return (
    <div>
      <div className="h-80">
        <ResponsiveContainer>
          <RadarChart data={data} outerRadius="75%">
            <PolarGrid stroke="#334155" />
            <PolarAngleAxis dataKey="metric" tick={{ fill: "#94a3b8", fontSize: 12 }} />
            <PolarRadiusAxis domain={[0, 100]} tick={false} axisLine={false} />
            <Radar name={a.player_name} dataKey="A" stroke="#38bdf8" fill="#38bdf8" fillOpacity={0.25} />
            <Radar name={b.player_name} dataKey="B" stroke="#f472b6" fill="#f472b6" fillOpacity={0.25} />
            <Tooltip
              contentStyle={{ background: "#0f172a", border: "1px solid #334155", borderRadius: 8 }}
              formatter={(v) => (v == null ? "no ranking" : `${ordinal(Math.round(Number(v)))} pct`)}
            />
            <Legend wrapperStyle={{ fontSize: 12 }} />
          </RadarChart>
        </ResponsiveContainer>
      </div>
      {missing.map((m) => <p key={m} className="mt-2 text-xs text-slate-400">{m}</p>)}
    </div>
  );
}
