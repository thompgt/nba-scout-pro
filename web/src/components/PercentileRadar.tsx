"use client";

import { Legend, PolarAngleAxis, PolarGrid, PolarRadiusAxis, Radar, RadarChart, ResponsiveContainer, Tooltip } from "recharts";
import { PERCENTILE_LABELS, type Profile } from "@/lib/types";

export default function PercentileRadar({ a, b }: { a: Profile; b: Profile }) {
  const data = Object.entries(PERCENTILE_LABELS).map(([key, label]) => ({
    metric: label,
    A: a.percentiles?.[key] ?? 0,
    B: b.percentiles?.[key] ?? 0,
  }));
  return (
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
            formatter={(v) => `${Number(v).toFixed(0)}th pct`}
          />
          <Legend wrapperStyle={{ fontSize: 12 }} />
        </RadarChart>
      </ResponsiveContainer>
    </div>
  );
}
