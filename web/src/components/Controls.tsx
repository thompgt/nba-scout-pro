"use client";

import { useRouter } from "next/navigation";
import { useTransition } from "react";
import type { PlayerOption } from "@/lib/types";

type Props = { seasons: string[]; players: PlayerOption[]; season: string; a: number; b: number };

const selectClass =
  "w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-100 focus:border-sky-400 focus:outline-none";

export default function Controls({ seasons, players, season, a, b }: Props) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();

  function go(next: Partial<{ season: string; a: number; b: number }>) {
    const params = new URLSearchParams({
      season: next.season ?? season,
      a: String(next.a ?? a),
      b: String(next.b ?? b),
    });
    startTransition(() => router.push(`/?${params}`, { scroll: false }));
  }

  return (
    <div
      className={`grid gap-3 rounded-2xl border border-slate-800 bg-slate-900/60 p-4 sm:grid-cols-3 ${pending ? "opacity-60" : ""}`}
      aria-busy={pending}
    >
      <label className="flex flex-col gap-1 text-xs font-medium text-slate-400">
        Season
        <select className={selectClass} value={season} onChange={(e) => go({ season: e.target.value })}>
          {seasons.map((s) => (
            <option key={s} value={s}>{s}</option>
          ))}
        </select>
      </label>
      {(["a", "b"] as const).map((side) => (
        <label key={side} className="flex flex-col gap-1 text-xs font-medium text-slate-400">
          <span className={side === "a" ? "text-player-a" : "text-player-b"}>Player {side.toUpperCase()}</span>
          <select
            className={selectClass}
            value={side === "a" ? a : b}
            onChange={(e) => go({ [side]: Number(e.target.value) })}
          >
            {players.map((p) => (
              <option key={p.player_id} value={p.player_id}>
                {p.player_name} ({p.team_abbreviation})
              </option>
            ))}
          </select>
        </label>
      ))}
    </div>
  );
}
