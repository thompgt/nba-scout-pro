import Image from "next/image";
import type { Profile } from "@/lib/types";

const pct = (v: number | null) => (v == null ? "–" : `${(v * 100).toFixed(1)}%`);

export default function PlayerCard({ profile: p, side }: { profile: Profile; side: "a" | "b" }) {
  const accent = side === "a" ? "border-player-a/50" : "border-player-b/50";
  const stats = [
    ["PTS", p.pts_pg.toFixed(1)],
    ["REB", p.reb_pg.toFixed(1)],
    ["AST", p.ast_pg.toFixed(1)],
    ["TS%", pct(p.ts_pct)],
    ["USG%", pct(p.usg_pct)],
    ["NET", p.net_rating == null ? "–" : p.net_rating.toFixed(1)],
  ];
  return (
    <div className={`flex items-center gap-4 rounded-2xl border ${accent} bg-slate-900/60 p-4 ${side === "b" ? "md:flex-row-reverse md:text-right" : ""}`}>
      <Image
        src={p.image_url}
        alt={p.player_name}
        width={130}
        height={95}
        className="h-auto w-28 shrink-0 rounded-xl bg-slate-800"
      />
      <div className="min-w-0 flex-1">
        <p className="truncate text-xl font-semibold">{p.player_name}</p>
        <p className="text-xs text-slate-400">
          {p.team_abbreviation} · {p.gp} GP · {p.mpg.toFixed(1)} MPG{p.age ? ` · age ${p.age}` : ""}
        </p>
        {p.archetype && (
          <span className="mt-2 inline-block rounded-full bg-slate-800 px-2.5 py-0.5 text-xs text-slate-300">
            {p.archetype}
          </span>
        )}
        <dl className={`mt-3 grid grid-cols-3 gap-x-3 gap-y-1 sm:grid-cols-6`}>
          {stats.map(([k, v]) => (
            <div key={k}>
              <dt className="text-[10px] uppercase tracking-wide text-slate-500">{k}</dt>
              <dd className="font-mono text-sm tabular-nums">{v}</dd>
            </div>
          ))}
        </dl>
      </div>
    </div>
  );
}
