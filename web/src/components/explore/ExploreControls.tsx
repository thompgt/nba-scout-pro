"use client";

import { useRouter } from "next/navigation";
import { useTransition } from "react";
import { exploreHref, type ExploreState } from "./href";
import { METRIC_KEYS, METRICS, metric, type MetricKey } from "@/lib/metrics";

const field =
  "w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-100 focus:border-sky-400 focus:outline-none disabled:opacity-50";
const labelClass = "flex min-w-0 flex-col gap-1 text-xs font-medium text-slate-400";
const GROUPS = [...new Set(METRIC_KEYS.map((k) => METRICS[k].group))];
const MINUTES = [0, 15, 20, 25, 30];

function MetricOptions() {
  return GROUPS.map((g) => (
    <optgroup key={g} label={g}>
      {METRIC_KEYS.filter((k) => METRICS[k].group === g).map((k) => <option key={k} value={k}>{METRICS[k].label}</option>)}
    </optgroup>
  ));
}

export default function ExploreControls({ state, seasons, teams, archetypes }: {
  state: ExploreState; seasons: string[]; teams: string[]; archetypes: string[];
}) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const go = (next: Partial<ExploreState>) => startTransition(() => router.push(exploreHref({ ...state, ...next }), { scroll: false }));

  function applyValue(raw: string) {
    const fv = raw.trim() === "" || !Number.isFinite(Number(raw)) ? undefined : Number(raw);
    if (fv !== state.fv) go({ fv });
  }

  return (
    <div className={`space-y-3 rounded-2xl border border-slate-800 bg-slate-900/60 p-4 ${pending ? "opacity-60" : ""}`} aria-busy={pending}>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <label className={labelClass}>
          Season
          <select className={field} value={state.season} onChange={(e) => go({ season: e.target.value })}>
            {seasons.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
        </label>
        <label className={labelClass}>
          Metric
          <select className={field} value={state.m} onChange={(e) => go({ m: e.target.value as MetricKey, order: undefined })}>
            <MetricOptions />
          </select>
        </label>
        <label className={labelClass}>
          Show
          <select className={field} value={state.by} onChange={(e) => go({ by: e.target.value as ExploreState["by"] })}>
            <option value="player">Players</option>
            <option value="team">Average by team</option>
            <option value="archetype">Average by archetype</option>
          </select>
        </label>
        <label className={labelClass}>
          Order
          <select className={field} value={state.order} onChange={(e) => go({ order: e.target.value as "asc" | "desc" })}>
            <option value="desc">Highest first</option>
            <option value="asc">Lowest first</option>
          </select>
        </label>
      </div>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-[1fr_1.4fr_1.4fr_2.6fr]">
        <label className={labelClass}>
          Team
          <select className={field} value={state.team ?? ""} onChange={(e) => go({ team: e.target.value || undefined })}>
            <option value="">All teams</option>
            {teams.map((t) => <option key={t} value={t}>{t}</option>)}
          </select>
        </label>
        <label className={labelClass}>
          Archetype
          <select className={field} value={state.arch ?? ""} onChange={(e) => go({ arch: e.target.value || undefined })}>
            <option value="">All archetypes</option>
            {archetypes.map((t) => <option key={t} value={t}>{t}</option>)}
          </select>
        </label>
        <label className={labelClass}>
          Minutes per game
          <select className={field} value={state.mpg} onChange={(e) => go({ mpg: Number(e.target.value) })}>
            {[...new Set([...MINUTES, state.mpg])].sort((a, b) => a - b).map((m) => (
              <option key={m} value={m}>{m === 0 ? "10 or more (all ranked)" : `${m} or more`}</option>
            ))}
          </select>
        </label>
        <fieldset className={`${labelClass} col-span-2 lg:col-span-1`}>
          <legend className="mb-1">Only players with</legend>
          <div className="grid grid-cols-[1fr_4.5rem_4.5rem] gap-1.5">
            <select aria-label="Filter metric" className={field} value={state.fm ?? ""}
                    onChange={(e) => go({ fm: (e.target.value || undefined) as MetricKey | undefined, fv: undefined })}>
              <option value="">Any stats</option>
              <MetricOptions />
            </select>
            <select aria-label="Filter direction" className={field} disabled={!state.fm} value={state.fop}
                    onChange={(e) => go({ fop: e.target.value as "min" | "max" })}>
              <option value="min">min</option>
              <option value="max">max</option>
            </select>
            <input
              key={`${state.fm}-${state.fv}`} aria-label="Filter value" className={field} disabled={!state.fm} type="number" step="0.1"
              defaultValue={state.fv} placeholder={state.fm && metric(state.fm).format === "percent" ? "%" : "value"}
              onBlur={(e) => applyValue(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter") applyValue(e.currentTarget.value); }}
            />
          </div>
        </fieldset>
      </div>
    </div>
  );
}
