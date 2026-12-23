import { archetypeColors } from "@/lib/archetypes";
import type { ArchetypeWeight } from "@/lib/types";

const SHOW_LABEL = 0.12; // label a segment inside the bar only when it is wide enough to read
const LIST_MIN = 0.05; // smaller shares are left out of the text list

function Bar({ name, mix, colors }: { name: string; mix: ArchetypeWeight[]; colors: Map<string, string> }) {
  const parts = mix.filter((m) => m.weight >= 0.005);
  const listed = parts.filter((m) => m.weight >= LIST_MIN);
  return (
    <div>
      <p className="mb-1.5 text-sm font-medium text-slate-200">{name}</p>
      <div className="flex h-7 w-full overflow-hidden rounded-lg bg-slate-800" role="img"
           aria-label={`${name}: ${listed.map((m) => `${m.archetype} ${Math.round(m.weight * 100)}%`).join(", ")}`}>
        {parts.map((m) => (
          <div key={m.archetype} title={`${m.archetype} ${Math.round(m.weight * 100)}%`}
               className="flex items-center justify-center overflow-hidden text-[11px] font-medium text-slate-950"
               style={{ width: `${m.weight * 100}%`, background: colors.get(m.archetype) }}>
            {m.weight >= SHOW_LABEL && <span className="truncate px-1">{Math.round(m.weight * 100)}%</span>}
          </div>
        ))}
      </div>
      <p className="mt-1.5 text-xs text-slate-400">
        {listed.map((m, i) => (
          <span key={m.archetype}>
            {i > 0 && " · "}
            <span style={{ color: colors.get(m.archetype) }}>●</span> {m.archetype} {Math.round(m.weight * 100)}%
          </span>
        ))}
      </p>
    </div>
  );
}

/** Head-to-head soft archetypes: each player's style as a blend of the season's archetypes, and how much of
 *  that blend the two share (sum over archetypes of the smaller of the two weights). */
export default function ArchetypeMix({ a, b, nameA, nameB, hardA, hardB }: {
  a: ArchetypeWeight[]; b: ArchetypeWeight[]; nameA: string; nameB: string; hardA: string | null; hardB: string | null;
}) {
  if (!a.length || !b.length) return <p className="text-sm text-slate-400">No archetype mix for these players yet.</p>;
  const colors = archetypeColors([...a, ...b].map((m) => m.archetype));
  const wb = new Map(b.map((m) => [m.archetype, m.weight]));
  const overlap = a.reduce((s, m) => s + Math.min(m.weight, wb.get(m.archetype) ?? 0), 0);
  const blended = [[nameA, a, hardA], [nameB, b, hardB]] as const;
  const notes = blended
    .filter(([, mix, hard]) => hard && mix[0] && mix[0].archetype !== hard)
    .map(([n, mix, hard]) => `${n} is labeled ${hard} but sits closer to a ${mix[0].archetype} blend`);
  return (
    <div className="space-y-4">
      <Bar name={nameA} mix={a} colors={colors} />
      <Bar name={nameB} mix={b} colors={colors} />
      <p className="text-sm text-slate-300">
        Style overlap: <span className="font-semibold text-slate-100">{Math.round(overlap * 100)}%</span>
        <span className="text-slate-500"> (100% = identical blend, 0% = nothing in common)</span>
      </p>
      {notes.length > 0 && <p className="text-xs text-amber-300">{notes.join(". ")}.</p>}
    </div>
  );
}
