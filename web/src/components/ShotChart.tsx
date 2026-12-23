import type { ShotBin, ShotZone } from "@/lib/types";

// Court coordinates are tenths of a foot with the hoop at (0, 0); bins are 20 units (2 ft) square.
const CELL = 20;

/** Diverging color by FG%: cold blue below ~35%, neutral around 45%, hot orange above ~55%. */
function fgColor(pct: number): string {
  const t = Math.max(0, Math.min(1, (pct - 0.3) / 0.35));
  const cold = [59, 130, 246];
  const mid = [226, 232, 240];
  const hot = [249, 115, 22];
  const [from, to, k] = t < 0.5 ? [cold, mid, t * 2] : [mid, hot, (t - 0.5) * 2];
  const c = from.map((v, i) => Math.round(v + (to[i] - v) * k));
  return `rgb(${c.join(",")})`;
}

function Court() {
  return (
    <g fill="none" stroke="#475569" strokeWidth={2}>
      <rect x={-250} y={-47.5} width={500} height={470} />
      <rect x={-80} y={-47.5} width={160} height={190} />
      <circle cx={0} cy={142.5} r={60} />
      <circle cx={0} cy={0} r={7.5} />
      <line x1={-30} y1={-7.5} x2={30} y2={-7.5} />
      <path d="M -40 0 A 40 40 0 0 0 40 0" />
      <path d="M -220 -47.5 L -220 92.5 A 237.5 237.5 0 0 0 220 92.5 L 220 -47.5" />
    </g>
  );
}

export default function ShotChart({ bins, zones }: { bins: ShotBin[]; zones: ShotZone[] }) {
  if (bins.length === 0) {
    return <p className="py-16 text-center text-sm text-slate-500">No shot data for this player-season.</p>;
  }
  const max = Math.max(...bins.map((b) => b.fga));
  const total = bins.reduce((s, b) => s + b.fga, 0);
  return (
    <div className="space-y-4">
      <svg viewBox="-255 -55 510 485" className="w-full" role="img" aria-label={`Shot chart, ${total} attempts`}>
        {bins.map((b) => (
          <rect
            key={`${b.bin_x}-${b.bin_y}`}
            x={-250 + b.bin_x * CELL}
            y={-50 + b.bin_y * CELL}
            width={CELL}
            height={CELL}
            fill={fgColor(b.fgm / b.fga)}
            fillOpacity={0.15 + 0.85 * Math.sqrt(b.fga / max)}
          >
            <title>{`${b.fgm}/${b.fga} (${((100 * b.fgm) / b.fga).toFixed(0)}%)`}</title>
          </rect>
        ))}
        <Court />
      </svg>
      <table className="w-full text-xs">
        <thead className="text-slate-500">
          <tr>
            <th className="py-1 text-left font-medium">Zone</th>
            <th className="py-1 text-right font-medium">Share</th>
            <th className="py-1 text-right font-medium">FG</th>
            <th className="py-1 text-right font-medium">FG%</th>
          </tr>
        </thead>
        <tbody className="font-mono tabular-nums">
          {zones.map((z) => (
            <tr key={z.shot_zone_basic} className="border-t border-slate-800">
              <td className="py-1 font-sans">{z.shot_zone_basic}</td>
              <td className="py-1 text-right">{(z.fga_share * 100).toFixed(0)}%</td>
              <td className="py-1 text-right">{z.fgm}/{z.fga}</td>
              <td className="py-1 text-right">{(z.fg_pct * 100).toFixed(1)}%</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
