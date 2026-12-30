import Link from "next/link";
import { ordinal, signed } from "@/lib/impact";
import type { ImpactRow } from "@/lib/types";
import ImpactPercentiles from "./ImpactPercentiles";

const A = "#38bdf8";
const B = "#f472b6";

/** Estimated impact for the two compared players, on the same percentile scale as the impact tab. */
export default function ImpactHeadToHead({ a, b, season }: { a?: ImpactRow; b?: ImpactRow; season: string }) {
  const series = [a && { row: a, color: A }, b && { row: b, color: B }].filter((s): s is { row: ImpactRow; color: string } => !!s);
  const verdict = a?.true_impact != null && b?.true_impact != null && a.true_impact !== b.true_impact
    ? (a.true_impact > b.true_impact ? a : b) : null;
  // a gap inside its own margin of error is noise, so do not name a winner (treats the two errors as independent)
  const close = verdict != null &&
    Math.abs(a!.true_impact! - b!.true_impact!) < 1.645 * Math.hypot(a!.true_impact_se ?? 0, b!.true_impact_se ?? 0);
  const flipped = !close && a && b && a.plus_minus_pg != null && b.plus_minus_pg != null && a.true_impact != null && b.true_impact != null &&
    Math.sign(a.plus_minus_pg - b.plus_minus_pg) !== Math.sign(a.true_impact - b.true_impact);
  return (
    <div className="space-y-4">
      {verdict && close && (
        <p className="text-sm text-slate-300">
          Too close to call: the gap between these two estimates ({signed(a!.true_impact)} and {signed(b!.true_impact)} per 48) is smaller
          than their margin of error.
        </p>
      )}
      {verdict && !close && (
        <p className="text-sm text-slate-300">
          Adjusted for teammates and opponents,{" "}
          <span className="font-semibold" style={{ color: verdict === a ? A : B }}>{verdict.player_name}</span> rates higher
          ({signed(verdict.true_impact)} per 48, {ordinal(verdict.pctl?.true_impact)} percentile).
          {flipped && <span className="text-amber-300"> Raw plus-minus ranks them the other way round.</span>}
        </p>
      )}
      {series.length > 0 ? <ImpactPercentiles series={series} /> : <p className="text-sm text-slate-400">No impact data for these players in {season}.</p>}
      <p className="text-xs text-slate-500">
        Supporting cast: {a?.player_name} {ordinal(a?.cast_pctl != null ? Math.round(a.cast_pctl) : null)} pctl ·{" "}
        {b?.player_name} {ordinal(b?.cast_pctl != null ? Math.round(b.cast_pctl) : null)} pctl.{" "}
        {a && <Link className="text-sky-400 hover:underline" href={`/impact?season=${season}&p=${a.player_id}`}>Full breakdown</Link>}
      </p>
    </div>
  );
}
