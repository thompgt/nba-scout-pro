import type { ImpactRow } from "@/lib/types";

const NET = "#38bdf8";
const ROW = 26;
const LEFT = 170;
const WIDTH = 760;
const PLOT = WIDTH - LEFT - 16;

const fmt = (v: number | null) => (v == null ? "–" : `${v > 0 ? "+" : ""}${v.toFixed(1)}`);

/** Estimate and range (1.645 standard errors; about 80% coverage in simulation), one row per player. Server-rendered SVG, no client JS. */
export default function ForestPlot({ rows, focus }: { rows: ImpactRow[]; focus: number }) {
  const values = rows.flatMap((r) => r.true_impact == null ? [] : [Math.abs(r.true_impact) + 1.645 * (r.true_impact_se ?? 0)]);
  // cap the axis so one very wide interval cannot squash the rest
  const lim = Math.min(20, Math.max(10, Math.ceil(Math.max(...values, 0) / 5) * 5));
  const x = (v: number) => LEFT + ((Math.max(-lim, Math.min(lim, v)) + lim) / (2 * lim)) * PLOT;
  const height = rows.length * ROW + 40;
  const ticks = Array.from({ length: (2 * lim) / 5 + 1 }, (_, i) => -lim + i * 5);

  return (
    <div className="overflow-x-auto">
      <div className="mb-2 flex gap-4 text-xs text-slate-400">
        <span className="flex items-center gap-1.5"><span className="h-2 w-4 rounded" style={{ background: NET }} /> Estimated impact</span>
        <span>dot = estimate, bar = likely range (clipped at the axis)</span>
      </div>
      <svg viewBox={`0 0 ${WIDTH} ${height}`} className="w-full min-w-[640px]" role="img" aria-label="Estimated impact per player with likely ranges">
        {ticks.map((t) => (
          <g key={t}>
            <line x1={x(t)} x2={x(t)} y1={8} y2={height - 24} stroke={t === 0 ? "#64748b" : "#1e293b"} strokeDasharray={t === 0 ? "4 3" : undefined} />
            <text x={x(t)} y={height - 8} textAnchor="middle" fontSize={11} fill="#64748b">{t > 0 ? `+${t}` : t}</text>
          </g>
        ))}
        {rows.map((r, i) => {
          const y = 18 + i * ROW;
          const isFocus = r.player_id === focus;
          return (
            <g key={r.player_id}>
              {isFocus && <rect x={0} y={y - ROW / 2 + 1} width={WIDTH} height={ROW - 2} rx={6} fill="#38bdf81a" />}
              <text x={LEFT - 10} y={y + 4} textAnchor="end" fontSize={12} fill={isFocus ? "#38bdf8" : "#cbd5e1"} fontWeight={isFocus ? 600 : 400}>
                {r.player_name} <tspan fill="#64748b" fontSize={10}>{r.team_abbreviation}</tspan>
              </text>
              {r.true_impact != null && r.true_impact_se != null && (
                <line x1={x(r.true_impact - 1.645 * r.true_impact_se)} x2={x(r.true_impact + 1.645 * r.true_impact_se)} y1={y} y2={y} stroke={NET} strokeWidth={4} strokeLinecap="round" opacity={0.8} />
              )}
              {r.true_impact != null && <circle cx={x(r.true_impact)} cy={y} r={4.5} fill={NET} />}
              <title>{`${r.player_name}: estimated impact ${fmt(r.true_impact)}`}</title>
            </g>
          );
        })}
      </svg>
      <p className="mt-1 text-center text-xs text-slate-500">Team points of margin per 48 minutes on court, adjusted for teammates and opponents</p>
    </div>
  );
}
