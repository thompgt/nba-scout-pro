import { getArchetypeMap, getArchetypeMix, getGames, getImpact, getPlayers, getProfile, getSeasons, getSeasonStats, getShotBins, getShotZones } from "@/lib/data";
import { similarPlayers } from "@/lib/similar";
import { searchSchema } from "@/lib/validation";
import ArchetypeMap from "./ArchetypeMap";
import ArchetypeMix from "./ArchetypeMix";
import Card from "./Card";
import Controls from "./Controls";
import FormChart from "./FormChart";
import ImpactHeadToHead from "./impact/ImpactHeadToHead";
import { enrichImpact } from "@/lib/impact";
import PercentileRadar from "./PercentileRadar";
import PlayerCard from "./PlayerCard";
import ScoutingReport from "./ScoutingReport";
import ShotChart from "./ShotChart";
import SimilarPlayers from "./SimilarPlayers";
import StatBars from "./StatBars";

const DEFAULT_A = 2544; // LeBron James
const DEFAULT_B = 201939; // Stephen Curry
const first = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v);

export default async function Dashboard({ searchParams }: { searchParams: PageProps<"/">["searchParams"] }) {
  const raw = await searchParams;
  const query = searchSchema.parse({ season: first(raw.season), a: first(raw.a), b: first(raw.b) });

  const seasons = await getSeasons();
  if (seasons.length === 0) {
    return (
      <Card title="No data yet">
        <p className="text-sm text-slate-400">
          Run <code className="font-mono">python -m pipeline run</code> to build and publish the gold tables.
        </p>
      </Card>
    );
  }
  const season = query.season && seasons.includes(query.season) ? query.season : seasons[0];
  const players = await getPlayers(season);
  const ids = new Set(players.map((p) => p.player_id));
  const pick = (id: number | undefined, fallbacks: number[], other?: number) =>
    id && ids.has(id) ? id : [...fallbacks, ...players.map((p) => p.player_id)].find((f) => ids.has(f) && f !== other);
  const aId = pick(query.a, [DEFAULT_A, DEFAULT_B], query.b);
  const bId = pick(query.b, [DEFAULT_B, DEFAULT_A], aId);
  if (!aId || !bId) return <Card title="Not enough qualified players in this season yet" />;

  const [a, b, map, binsA, binsB, zonesA, zonesB, impactRaw, mixA, mixB, gamesA, gamesB, stats] = await Promise.all([
    getProfile(season, aId),
    getProfile(season, bId),
    getArchetypeMap(season),
    getShotBins(season, aId),
    getShotBins(season, bId),
    getShotZones(season, aId),
    getShotZones(season, bId),
    getImpact(season),
    getArchetypeMix(season, aId),
    getArchetypeMix(season, bId),
    getGames(season, aId),
    getGames(season, bId),
    getSeasonStats(season),
  ]);
  const impact = enrichImpact(impactRaw);
  const impactA = impact.find((r) => r.player_id === aId);
  const impactB = impact.find((r) => r.player_id === bId);
  if (!a || !b) return <Card title="Player not found" />;

  return (
    <div className="space-y-6">
      <Controls seasons={seasons} players={players} season={season} a={aId} b={bId} />

      <div className="grid items-center gap-4 md:grid-cols-[1fr_auto_1fr]">
        <PlayerCard profile={a} side="a" />
        <span className="text-center text-sm font-medium uppercase tracking-widest text-slate-500">vs</span>
        <PlayerCard profile={b} side="b" />
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Percentile profile" subtitle={`Within ${season}, qualified players only (≥10 GP, ≥10 MPG)`}>
          <PercentileRadar a={a} b={b} />
        </Card>
        <Card title="Box score" subtitle="Per game, or scaled to 36 minutes">
          <StatBars a={a} b={b} />
        </Card>
      </div>

      <Card title="Recent form" subtitle="Dots are single games, lines are the average of the last 10. Regular season, play-in and playoffs.">
        <FormChart a={{ name: a.player_name, games: gamesA }} b={{ name: b.player_name, games: gamesB }} />
      </Card>

      <Card title="Archetype mix" subtitle="Each player's style as a blend of this season's archetypes (PyTorch autoencoder on the same stats as the archetype map)">
        <ArchetypeMix a={mixA} b={mixB} nameA={a.player_name} nameB={b.player_name} hardA={a.archetype} hardB={b.archetype} />
      </Card>

      <Card title="Estimated Impact" subtitle="Points of team margin per 48 minutes, adjusted for teammates and opponents, as season percentiles">
        <ImpactHeadToHead a={impactA} b={impactB} season={season} />
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title={`${a.player_name} shot chart`} subtitle="Color = FG%, opacity = volume (2 ft cells)">
          <ShotChart bins={binsA} zones={zonesA} />
        </Card>
        <Card title={`${b.player_name} shot chart`} subtitle="Color = FG%, opacity = volume (2 ft cells)">
          <ShotChart bins={binsB} zones={zonesB} />
        </Card>
      </div>

      <Card title="Similar players" subtitle={`Closest playing styles in ${season}. Choose one to compare.`}>
        <SimilarPlayers a={a} b={b} matchesA={similarPlayers(stats, aId)} matchesB={similarPlayers(stats, bId)} season={season} />
      </Card>

      <Card title="League landscape" subtitle="K-Means archetypes on per-100 and rate stats, projected with PCA">
        <ArchetypeMap points={map} a={aId} b={bId} />
      </Card>

      <Card title="AI scouting report" subtitle="Written by Gemini from the profile, style, shot zones, impact and recent form above">
        <ScoutingReport key={`${season}-${aId}-${bId}`} season={season} a={aId} b={bId} />
      </Card>
    </div>
  );
}
