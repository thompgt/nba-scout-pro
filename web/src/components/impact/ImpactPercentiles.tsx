import { ordinal, signed, type PctlMetric } from "@/lib/impact";
import type { ImpactRow } from "@/lib/types";

const METRICS: { key: PctlMetric; label: string; note: string }[] = [
  { key: "plus_minus_pg", label: "Raw plus-minus", note: "no context" },
  { key: "naive_on_off", label: "Naive on/off", note: "no adjustment" },
  { key: "apm_off", label: "Offense", note: "network model" },
  { key: "apm_def", label: "Defense", note: "network model" },
  { key: "dml_theta", label: "Double ML", note: "cross-check" },
  { key: "psm_ate", label: "Propensity weighting", note: "cross-check" },
  { key: "true_impact", label: "True impact", note: "network, teammates + opponents held constant" },
];

export type Series = { row: ImpactRow; color: string };

/** One bar per metric: where each player ranks in the season (0 = worst, 100 = best) among qualified players. Reading down the bars shows how much context changes the picture. */
export default function ImpactPercentiles({ series }: { series: Series[] }) {
  return (
    <div className="space-y-3">
      {METRICS.map((m) => (
        <div key={m.key} className="grid grid-cols-[8.5rem_1fr] items-center gap-3 sm:grid-cols-[10rem_1fr_15rem]">
          <div>
            <p className={`text-sm ${m.key === "true_impact" ? "font-semibold text-slate-100" : "text-slate-300"}`}>{m.label}</p>
            <p className="text-[11px] text-slate-500">{m.note}</p>
          </div>
          <div className="relative h-6 rounded-full bg-slate-800">
            <div className="absolute inset-y-0 left-1/2 w-px bg-slate-600" aria-hidden />
            {series.map(({ row, color }) => {
              const p = row.pctl?.[m.key];
              if (p == null) return null;
              return (
                <div
                  key={row.player_id}
                  className="absolute top-1/2 h-4 w-4 -translate-x-1/2 -translate-y-1/2 rounded-full ring-2 ring-slate-950"
                  style={{ left: `${p}%`, background: color }}
                  title={`${row.player_name}: ${signed(row[m.key])} (${ordinal(p)} percentile)`}
                />
              );
            })}
          </div>
          <div className="col-span-2 flex gap-3 text-xs tabular-nums sm:col-span-1 sm:justify-end">
            {series.map(({ row, color }) => (
              <span key={row.player_id} style={{ color }} className="whitespace-nowrap">
                {signed(row[m.key])} · {row.pctl?.[m.key] == null ? "n/a" : `${ordinal(row.pctl[m.key])} pctl`}
              </span>
            ))}
          </div>
        </div>
      ))}
      <div className="grid grid-cols-[8.5rem_1fr] gap-3 text-[11px] text-slate-500 sm:grid-cols-[10rem_1fr_15rem]">
        <span />
        <div className="relative h-4">
          <span className="absolute left-0">0 · worst</span>
          <span className="absolute left-1/2 -translate-x-1/2">50</span>
          <span className="absolute right-0">100 · best</span>
        </div>
        <span className="hidden sm:block" />
      </div>
    </div>
  );
}
