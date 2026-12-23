"use client";

import { useMemo, useState } from "react";
import type { ImpactRow } from "@/lib/types";

type Key = "player_name" | "exp_min" | "plus_minus_pg" | "apm_off" | "apm_def" | "dml_theta" | "psm_ate" | "true_impact" | "cast_pctl";
const COLUMNS: { key: Key; label: string; title: string }[] = [
  { key: "player_name", label: "Player", title: "" },
  { key: "exp_min", label: "Exp. min", title: "Pre-game expected minutes (previous 10 games)" },
  { key: "plus_minus_pg", label: "Raw +/-", title: "On-court plus-minus per game: ignores teammates and opponents" },
  { key: "apm_off", label: "Off", title: "Offensive value per 48 (network model)" },
  { key: "apm_def", label: "Def", title: "Defensive value per 48 (network model, positive = good)" },
  { key: "dml_theta", label: "DML", title: "Double ML cross-check per 48 (rotation players with missed games)" },
  { key: "psm_ate", label: "IPW", title: "Propensity-weighting cross-check per 48" },
  { key: "true_impact", label: "True impact", title: "Network adjusted plus-minus per 48: every teammate and opponent held constant" },
  { key: "cast_pctl", label: "Cast pctl", title: "Supporting-cast strength (network value of teammates), percentile" },
];

const signed = (v: number | null) => (v == null ? "–" : `${v > 0 ? "+" : ""}${v.toFixed(1)}`);

export default function ImpactTable({ rows, focus }: { rows: ImpactRow[]; focus: number }) {
  const [sort, setSort] = useState<{ key: Key; desc: boolean }>({ key: "true_impact", desc: true });
  const sorted = useMemo(() => {
    const dir = sort.desc ? -1 : 1;
    return [...rows].sort((a, b) => {
      const va = a[sort.key], vb = b[sort.key];
      if (va == null) return 1;
      if (vb == null) return -1;
      return (typeof va === "string" ? va.localeCompare(vb as string) : (va as number) - (vb as number)) * dir;
    });
  }, [rows, sort]);

  return (
    <div className="max-h-[32rem] overflow-auto rounded-lg border border-slate-800">
      <table className="w-full text-sm">
        <thead className="sticky top-0 bg-slate-900 text-xs text-slate-400">
          <tr>
            {COLUMNS.map((c) => (
              <th key={c.key} title={c.title} className={`px-3 py-2 font-medium ${c.key === "player_name" ? "text-left" : "text-right"}`}>
                <button
                  className="hover:text-slate-200"
                  onClick={() => setSort((s) => ({ key: c.key, desc: s.key === c.key ? !s.desc : c.key !== "player_name" }))}
                >
                  {c.label}{sort.key === c.key ? (sort.desc ? " ↓" : " ↑") : ""}
                </button>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {sorted.map((r) => (
            <tr key={r.player_id} className={`border-t border-slate-800 ${r.player_id === focus ? "bg-sky-400/10" : ""}`}>
              <td className="px-3 py-1.5 text-slate-200">
                {r.player_name} <span className="text-xs text-slate-500">{r.team_abbreviation}</span>
              </td>
              <td className="px-3 py-1.5 text-right tabular-nums text-slate-400">{r.exp_min?.toFixed(0) ?? "–"}</td>
              <td className="px-3 py-1.5 text-right tabular-nums text-slate-400">{signed(r.plus_minus_pg)}</td>
              <td className="px-3 py-1.5 text-right tabular-nums text-emerald-300">{signed(r.apm_off)}</td>
              <td className="px-3 py-1.5 text-right tabular-nums text-cyan-300">{signed(r.apm_def)}</td>
              <td className="px-3 py-1.5 text-right tabular-nums text-violet-300">{signed(r.dml_theta)}</td>
              <td className="px-3 py-1.5 text-right tabular-nums text-amber-300">{signed(r.psm_ate)}</td>
              <td className="px-3 py-1.5 text-right font-semibold tabular-nums text-slate-100">{signed(r.true_impact)}</td>
              <td className="px-3 py-1.5 text-right tabular-nums text-slate-400">{r.cast_pctl?.toFixed(0) ?? "–"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
