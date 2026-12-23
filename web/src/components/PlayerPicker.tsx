"use client";

import { useId, useMemo, useRef, useState } from "react";
import type { PlayerOption } from "@/lib/types";

type Props = {
  label: string;
  labelClass?: string;
  players: PlayerOption[];
  value: number;
  onChange: (playerId: number) => void;
};

const fieldClass =
  "w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-100 placeholder:text-slate-500 focus:border-sky-400 focus:outline-none";

/** Strip accents so "jokic" finds "Jokić" and "doncic" finds "Dončić". */
const fold = (s: string) => s.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase();

/** Team filter + type-to-search combobox (WAI-ARIA combobox pattern, full keyboard support). */
export default function PlayerPicker({ label, labelClass = "", players, value, onChange }: Props) {
  const id = useId();
  const current = players.find((p) => p.player_id === value);
  const teams = useMemo(() => [...new Set(players.map((p) => p.team_abbreviation))].sort(), [players]);
  const [team, setTeam] = useState<string>("");
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const listRef = useRef<HTMLUListElement>(null);

  const matches = useMemo(() => {
    const q = fold(query.trim());
    return players.filter(
      (p) => (!team || p.team_abbreviation === team) && (!q || fold(`${p.player_name} ${p.team_abbreviation}`).includes(q)),
    );
  }, [players, team, query]);

  function choose(p: PlayerOption | undefined) {
    if (!p) return;
    setOpen(false);
    setQuery("");
    if (p.player_id !== value) onChange(p.player_id);
  }

  function move(delta: number) {
    setOpen(true);
    setActive((i) => {
      const next = Math.max(0, Math.min(matches.length - 1, i + delta));
      listRef.current?.children[next]?.scrollIntoView({ block: "nearest" });
      return next;
    });
  }

  return (
    <div className="flex flex-col gap-1 text-xs font-medium text-slate-400">
      <span className={labelClass}>{label}</span>
      <div className="grid grid-cols-[5.5rem_1fr] gap-2">
        <select
          aria-label={`${label} team filter`}
          className={fieldClass}
          value={team}
          onChange={(e) => {
            setTeam(e.target.value);
            setActive(0);
            setOpen(true);
          }}
        >
          <option value="">All</option>
          {teams.map((t) => (
            <option key={t} value={t}>{t}</option>
          ))}
        </select>
        <div className="relative">
          <input
            role="combobox"
            aria-label={`${label} player`}
            aria-expanded={open}
            aria-controls={`${id}-list`}
            aria-activedescendant={open && matches[active] ? `${id}-${matches[active].player_id}` : undefined}
            aria-autocomplete="list"
            className={fieldClass}
            placeholder={current ? `${current.player_name} (${current.team_abbreviation})` : "Search players…"}
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setActive(0);
              setOpen(true);
            }}
            onFocus={() => setOpen(true)}
            onBlur={() => setTimeout(() => setOpen(false), 120)}
            onKeyDown={(e) => {
              if (e.key === "ArrowDown") { e.preventDefault(); move(1); }
              else if (e.key === "ArrowUp") { e.preventDefault(); move(-1); }
              else if (e.key === "Enter") { e.preventDefault(); choose(matches[active]); }
              else if (e.key === "Escape") { setOpen(false); setQuery(""); }
            }}
          />
          {open && (
            <ul
              id={`${id}-list`}
              ref={listRef}
              role="listbox"
              className="absolute z-20 mt-1 max-h-72 w-full overflow-auto rounded-lg border border-slate-700 bg-slate-900 py-1 shadow-xl"
            >
              {matches.length === 0 && <li className="px-3 py-2 text-slate-500">No players match</li>}
              {matches.map((p, i) => (
                <li
                  key={p.player_id}
                  id={`${id}-${p.player_id}`}
                  role="option"
                  aria-selected={p.player_id === value}
                  onMouseDown={(e) => e.preventDefault()}
                  onMouseEnter={() => setActive(i)}
                  onClick={() => choose(p)}
                  className={`flex cursor-pointer justify-between px-3 py-1.5 text-sm ${
                    i === active ? "bg-slate-800 text-slate-100" : "text-slate-300"
                  } ${p.player_id === value ? "font-semibold" : "font-normal"}`}
                >
                  <span>{p.player_name}</span>
                  <span className="text-xs text-slate-500">{p.team_abbreviation}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}
