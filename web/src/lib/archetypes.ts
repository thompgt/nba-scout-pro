/** One color per archetype name, shared by the archetype map and the archetype mix so they always match. */
export const ARCHETYPE_PALETTE = ["#a78bfa", "#34d399", "#fbbf24", "#60a5fa", "#f87171", "#2dd4bf", "#fb923c", "#94a3b8"];

export function archetypeColors(names: Iterable<string>): Map<string, string> {
  const sorted = [...new Set(names)].sort();
  return new Map(sorted.map((n, i) => [n, ARCHETYPE_PALETTE[i % ARCHETYPE_PALETTE.length]]));
}
