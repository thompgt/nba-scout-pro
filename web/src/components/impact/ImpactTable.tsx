"use client";

import { useMemo, useState } from "react";
import type { ImpactRow } from "@/lib/types";

type Key = "player_name" | "games_off" | "plus_minus_pg" | "naive_on_off" | "psm_ate" | "dml_theta" | "true_impact" | "cast_pctl";
const COLUMNS: { key: Key; label: string; title: string }[] = [
  { key: "player_name", label: "Player", title: "" },
  { key: "games_off", label: "Missed", title: "Team games he missed (the comparison group)" },
  { key: "plus_minus_pg", label: "Raw +/-", title: "On-court plus-minus per game: ignores teammates" },
  { key: "naive_on_off", label: "Naive on/off", title: "Team margin when he plays minus when he sits, unadjusted" },
  { key: "psm_ate", label: "PSM", title: "Propensity score matching estimate (ATE)" },
  { key: "dml_theta", label: "DML", title: "Double ML estimate (partially linear)" },
  { key: "true_impact", label: "True impact", title: "Average of the two causal estimates" },
  { key: "cast_pctl", label: "Cast pctl", title: "Supporting-cast strength when he plays (percentile)" },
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
              <td className="px-3 py-1.5 text-right tabular-nums text-slate-400">{r.games_off}</td>
              <td className="px-3 py-1.5 text-right tabular-nums text-slate-400">{signed(r.plus_minus_pg)}</td>
              <td className="px-3 py-1.5 text-right tabular-nums text-slate-400">{signed(r.naive_on_off)}</td>
              <td className="px-3 py-1.5 text-right tabular-nums text-amber-300">{signed(r.psm_ate)}</td>
              <td className="px-3 py-1.5 text-right tabular-nums text-violet-300">{signed(r.dml_theta)}</td>
              <td className="px-3 py-1.5 text-right font-semibold tabular-nums text-slate-100">
                {r.identifiable ? signed(r.true_impact) : <span className="text-xs font-normal text-slate-500" title="Needs ≥5 missed and ≥10 played games">n/a</span>}
              </td>
              <td className="px-3 py-1.5 text-right tabular-nums text-slate-400">{r.cast_pctl?.toFixed(0) ?? "–"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
