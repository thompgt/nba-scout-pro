"use client";

import { useRouter } from "next/navigation";
import { useTransition } from "react";
import type { PlayerOption } from "@/lib/types";
import PlayerPicker from "../PlayerPicker";

type State = { season: string; team: string; p: number };
type Props = State & { seasons: string[]; teams: string[]; players: PlayerOption[] };

const selectClass =
  "w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-100 focus:border-sky-400 focus:outline-none";

export default function ImpactControls({ seasons, teams, players, season, team, p }: Props) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();

  function go(next: Partial<State>) {
    const s = { season, team, p, ...next };
    const params = new URLSearchParams({ season: s.season, p: String(s.p) });
    if (s.team) params.set("team", s.team);
    startTransition(() => router.push(`/impact?${params}`, { scroll: false }));
  }

  return (
    <div
      className={`grid gap-3 rounded-2xl border border-slate-800 bg-slate-900/60 p-4 sm:grid-cols-[10rem_10rem_1fr] ${pending ? "opacity-60" : ""}`}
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
      <label className="flex flex-col gap-1 text-xs font-medium text-slate-400">
        Leaderboard team
        <select className={selectClass} value={team} onChange={(e) => go({ team: e.target.value })}>
          <option value="">All teams</option>
          {teams.map((t) => (
            <option key={t} value={t}>{t}</option>
          ))}
        </select>
      </label>
      <PlayerPicker label="Focus player" labelClass="text-player-a" players={players} value={p} onChange={(id) => go({ p: id })} />
    </div>
  );
}
