import Link from "next/link";
import type { Match } from "@/lib/similar";
import type { Profile } from "@/lib/types";

function List({ player, matches, color, href }: { player: Profile; matches: Match[]; color: string; href: (id: number) => string }) {
  return (
    <div>
      <p className="mb-2 flex items-center gap-2 text-sm font-medium text-slate-200">
        <span className="h-2.5 w-2.5 rounded-full" style={{ background: color }} aria-hidden /> Plays like {player.player_name}
      </p>
      {matches.length === 0 && <p className="text-sm text-slate-400">No matches: this player is missing some of the stats needed.</p>}
      <ol className="divide-y divide-slate-800">
        {matches.map(({ player: p, closeness, differences }) => (
          <li key={p.player_id}>
            <Link href={href(p.player_id)} scroll={false} className="flex items-baseline justify-between gap-3 rounded-lg px-2 py-2 hover:bg-slate-800/60"
                  aria-label={`Compare ${player.player_name} with ${p.player_name}`}>
              <span className="min-w-0">
                <span className="text-sm text-slate-100">{p.player_name}</span>{" "}
                <span className="text-xs text-slate-500">{p.team_abbreviation}{p.archetype && ` · ${p.archetype}`}</span>
                <span className="block text-xs text-slate-400">{differences.length ? `but ${differences.join(", ")}` : "no major differences"}</span>
              </span>
              <span className={`shrink-0 text-xs ${closeness === "Loose" ? "text-amber-300" : "text-slate-300"}`}>{closeness}</span>
            </Link>
          </li>
        ))}
      </ol>
    </div>
  );
}

/** The five closest players by style for each side. Choosing one compares the two. */
export default function SimilarPlayers({ a, b, matchesA, matchesB, season }: {
  a: Profile; b: Profile; matchesA: Match[]; matchesB: Match[]; season: string;
}) {
  return (
    <div className="space-y-4">
      <div className="grid gap-6 md:grid-cols-2">
        <List player={a} matches={matchesA} color="#38bdf8" href={(id) => `/?season=${season}&a=${a.player_id}&b=${id}`} />
        <List player={b} matches={matchesB} color="#f472b6" href={(id) => `/?season=${season}&a=${id}&b=${b.player_id}`} />
      </div>
      <p className="text-xs text-slate-500">
        Based on scoring, usage, assists, three-point and free throw rates, rebounding, steals and blocks. It compares roles, not quality.
        &quot;Loose&quot; means nobody plays much like this player: the match is farther away than 9 in 10 players&apos; closest match.
      </p>
    </div>
  );
}
