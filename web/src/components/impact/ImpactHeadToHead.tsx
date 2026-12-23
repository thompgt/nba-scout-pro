import Link from "next/link";
import { ordinal, signed } from "@/lib/impact";
import type { ImpactRow } from "@/lib/types";
import ImpactPercentiles from "./ImpactPercentiles";

const A = "#38bdf8";
const B = "#f472b6";

function Missing({ name }: { name: string }) {
  return <p className="text-sm text-slate-400">{name}: not enough missed games this season for a causal estimate.</p>;
}

/** True Impact for the two compared players, on the same percentile scale as the True Impact tab. */
export default function ImpactHeadToHead({ a, b, season }: { a?: ImpactRow; b?: ImpactRow; season: string }) {
  const both = [a && { row: a, color: A }, b && { row: b, color: B }].filter(
    (s): s is { row: ImpactRow; color: string } => !!s && s.row.identifiable,
  );
  const verdict =
    a?.identifiable && b?.identifiable && a.shrunk != null && b.shrunk != null
      ? a.shrunk === b.shrunk
        ? null
        : a.shrunk > b.shrunk ? a : b
      : null;
  return (
    <div className="space-y-4">
      {verdict && (
        <p className="text-sm text-slate-300">
          After adjusting for teammates, opponent and schedule,{" "}
          <span className="font-semibold" style={{ color: verdict === a ? A : B }}>{verdict.player_name}</span> rates higher
          ({signed(verdict.shrunk)}, {ordinal(verdict.pctl?.shrunk)} percentile).
          {a && b && a.pctl?.plus_minus_pg != null && b.pctl?.plus_minus_pg != null &&
            Math.sign(a.pctl.plus_minus_pg - b.pctl.plus_minus_pg) !== Math.sign((a.shrunk ?? 0) - (b.shrunk ?? 0)) && (
              <span className="text-amber-300"> Raw plus-minus ranks them the other way round.</span>
            )}
        </p>
      )}
      {both.length > 0 && <ImpactPercentiles series={both} />}
      {a && !a.identifiable && <Missing name={a.player_name} />}
      {b && !b.identifiable && <Missing name={b.player_name} />}
      {(!a || !b) && <p className="text-sm text-slate-400">No impact data for one of these players in {season}.</p>}
      <p className="text-xs text-slate-500">
        Supporting cast: {a?.player_name} {ordinal(a?.cast_pctl != null ? Math.round(a.cast_pctl) : null)} pctl ·{" "}
        {b?.player_name} {ordinal(b?.cast_pctl != null ? Math.round(b.cast_pctl) : null)} pctl.{" "}
        {a && <Link className="text-sky-400 hover:underline" href={`/impact?season=${season}&p=${a.player_id}`}>Full breakdown</Link>}
      </p>
    </div>
  );
}
