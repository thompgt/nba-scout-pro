import type { ArchetypeWeight } from "./types";

/** One color per archetype name, shared by the archetype map and the archetype mix so they always match. */
export const ARCHETYPE_PALETTE = ["#a78bfa", "#34d399", "#fbbf24", "#60a5fa", "#f87171", "#2dd4bf", "#fb923c", "#94a3b8"];

export function archetypeColors(names: Iterable<string>): Map<string, string> {
  const sorted = [...new Set(names)].sort();
  return new Map(sorted.map((n, i) => [n, ARCHETYPE_PALETTE[i % ARCHETYPE_PALETTE.length]]));
}

/** How much of two style blends is shared, 0 to 1: the sum over archetypes of the smaller of the two weights. */
export function mixOverlap(a: ArchetypeWeight[], b: ArchetypeWeight[]): number | null {
  if (!a.length || !b.length) return null;
  const wb = new Map(b.map((m) => [m.archetype, m.weight]));
  return a.reduce((s, m) => s + Math.min(m.weight, wb.get(m.archetype) ?? 0), 0);
}
