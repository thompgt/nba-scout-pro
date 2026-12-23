"use client";

import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { Profile } from "@/lib/types";

const METRICS = [
  ["PTS", "pts_pg"],
  ["REB", "reb_pg"],
  ["AST", "ast_pg"],
  ["STL", "stl_pg"],
  ["BLK", "blk_pg"],
] as const;

export default function StatBars({ a, b }: { a: Profile; b: Profile }) {
  const [per36, setPer36] = useState(false);
  const scale = (p: Profile) => (per36 && p.mpg > 0 ? 36 / p.mpg : 1);
  const data = METRICS.map(([label, key]) => ({
    metric: label,
    A: +(a[key] * scale(a)).toFixed(1),
    B: +(b[key] * scale(b)).toFixed(1),
  }));
  return (
    <div>
      <div className="mb-3 inline-flex rounded-lg border border-slate-700 p-0.5 text-xs" role="group" aria-label="Stat scale">
        {[false, true].map((v) => (
          <button
            key={String(v)}
            type="button"
            onClick={() => setPer36(v)}
            aria-pressed={per36 === v}
            className={`rounded-md px-3 py-1 ${per36 === v ? "bg-slate-700 text-white" : "text-slate-400 hover:text-slate-200"}`}
          >
            {v ? "Per 36" : "Per game"}
          </button>
        ))}
      </div>
      <div className="h-72">
        <ResponsiveContainer>
          <BarChart data={data}>
            <CartesianGrid stroke="#1e293b" vertical={false} />
            <XAxis dataKey="metric" tick={{ fill: "#94a3b8", fontSize: 12 }} axisLine={false} tickLine={false} />
            <YAxis tick={{ fill: "#94a3b8", fontSize: 12 }} axisLine={false} tickLine={false} width={32} />
            <Tooltip cursor={{ fill: "#1e293b" }} contentStyle={{ background: "#0f172a", border: "1px solid #334155", borderRadius: 8 }} />
            <Legend wrapperStyle={{ fontSize: 12 }} />
            <Bar name={a.player_name} dataKey="A" fill="#38bdf8" radius={[4, 4, 0, 0]} />
            <Bar name={b.player_name} dataKey="B" fill="#f472b6" radius={[4, 4, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
