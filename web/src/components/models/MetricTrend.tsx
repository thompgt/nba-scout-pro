"use client";

import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

export const SEASON_COLORS = ["#38bdf8", "#fb923c", "#a78bfa", "#2dd4bf", "#f472b6"];

export type TrendRow = { label: string } & Record<string, number | string | null>;

/** One metric across pipeline builds (x), one line per season. */
export default function MetricTrend({ rows, seasons, digits = 3 }: { rows: TrendRow[]; seasons: string[]; digits?: number }) {
  return (
    <div className="h-48">
      <ResponsiveContainer>
        <LineChart data={rows} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
          <CartesianGrid stroke="#1e293b" />
          <XAxis dataKey="label" tick={{ fill: "#64748b", fontSize: 10 }} interval="preserveStartEnd" />
          <YAxis tick={{ fill: "#64748b", fontSize: 11 }} width={52} domain={["auto", "auto"]}
                 tickFormatter={(v: number) => v.toFixed(Math.abs(v) >= 100 ? 0 : digits)} />
          <Tooltip
            contentStyle={{ background: "#0f172a", border: "1px solid #334155", borderRadius: 8, fontSize: 12 }}
            formatter={(v) => (typeof v === "number" ? v.toFixed(digits) : String(v))}
          />
          <Legend wrapperStyle={{ fontSize: 11 }} />
          {seasons.map((s, i) => (
            <Line key={s} dataKey={s} name={s} stroke={SEASON_COLORS[i % SEASON_COLORS.length]} strokeWidth={2}
                  dot={{ r: 3 }} connectNulls isAnimationActive={false} />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
