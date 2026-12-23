"use client";

import { CartesianGrid, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { SEASON_COLORS } from "./MetricTrend";

export type SweepRow = { k: number } & Record<string, number>;

/** Silhouette score for every cluster count from the latest run of each season; the dashed line is the k in use. */
export default function KSweep({ rows, seasons, chosen }: { rows: SweepRow[]; seasons: string[]; chosen: number | null }) {
  return (
    <div className="h-64">
      <ResponsiveContainer>
        <LineChart data={rows} margin={{ top: 16, right: 12, bottom: 16, left: 0 }}>
          <CartesianGrid stroke="#1e293b" />
          <XAxis dataKey="k" type="number" domain={["dataMin", "dataMax"]} allowDecimals={false} tick={{ fill: "#64748b", fontSize: 11 }}
                 label={{ value: "Number of clusters (k)", position: "insideBottom", offset: -8, fill: "#64748b", fontSize: 11 }} />
          <YAxis tick={{ fill: "#64748b", fontSize: 11 }} width={44} domain={["auto", "auto"]} tickFormatter={(v: number) => v.toFixed(2)} />
          {chosen != null && <ReferenceLine x={chosen} stroke="#94a3b8" strokeDasharray="4 3" label={{ value: "in use", fill: "#94a3b8", fontSize: 10, position: "top" }} />}
          <Tooltip
            contentStyle={{ background: "#0f172a", border: "1px solid #334155", borderRadius: 8, fontSize: 12 }}
            labelFormatter={(k) => `k = ${k}`}
            formatter={(v) => (typeof v === "number" ? v.toFixed(3) : String(v))}
          />
          <Legend verticalAlign="bottom" wrapperStyle={{ fontSize: 11, paddingTop: 20 }} />
          {seasons.map((s, i) => (
            <Line key={s} dataKey={s} name={s} stroke={SEASON_COLORS[i % SEASON_COLORS.length]} strokeWidth={2} dot={{ r: 3 }} isAnimationActive={false} />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
