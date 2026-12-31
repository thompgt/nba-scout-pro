import type { ExploreQuery } from "@/lib/explore";

export type ExploreState = Omit<ExploreQuery, "order"> & { season: string; order?: "asc" | "desc" };

/** The whole view lives in the URL, so any table can be bookmarked or shared. Unset and default values are left out. */
export function exploreHref(s: ExploreState): string {
  const params = new URLSearchParams({ season: s.season, m: s.m });
  if (s.by !== "player") params.set("by", s.by);
  if (s.order) params.set("order", s.order);
  if (s.team) params.set("team", s.team);
  if (s.arch) params.set("arch", s.arch);
  if (s.mpg) params.set("mpg", String(s.mpg));
  if (s.fm) {
    params.set("fm", s.fm);
    params.set("fop", s.fop);
    if (s.fv != null) params.set("fv", String(s.fv));
  }
  return `/explore?${params}`;
}
