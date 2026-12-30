import { getMlflowData, type Build, type ModelKind, type ModelRun } from "@/lib/mlflow";
import Card from "../Card";
import KSweep, { type SweepRow } from "./KSweep";
import MetricTrend, { type TrendRow } from "./MetricTrend";

type MetricDef = { key: string; label: string; help: string; digits?: number; value?: (r: ModelRun) => number | undefined };

const METRICS: Record<ModelKind, MetricDef[]> = {
  archetypes: [
    { key: "silhouette", label: "Silhouette score", help: "How well separated the clusters are (−1 to 1, higher is clearer)." },
    { key: "pca_var", label: "Variance shown on the map", help: "Share of the feature variance the 2D archetype map captures.",
      value: (r) => (r.metrics.pca_var_pc1 ?? NaN) + (r.metrics.pca_var_pc2 ?? NaN) },
    { key: "inertia", label: "Inertia", help: "Within-cluster spread (lower is tighter; grows with the number of players).", digits: 0 },
    { key: "smallest_cluster", label: "Smallest cluster", help: "Players in the smallest archetype; very small clusters are unstable.", digits: 0 },
  ],
  true_impact: [
    { key: "network_lambda", label: "Ridge strength (λ)", help: "Chosen by cross-validation; a jump means the data now supports more or less shrinkage.", digits: 0 },
    { key: "identifiable_share", label: "Identifiable players", help: "Share of qualified players with enough games played and missed for the cross-checks." },
    { key: "true_impact_se_median", label: "Median standard error", help: "Typical uncertainty of a player's impact per 48 (lower is more precise)." },
    { key: "corr_apm_dml", label: "Agreement with double ML", help: "Correlation between the network estimate and the noisy per-player double ML cross-check. A diagnostic only, not evidence that either is right." },
  ],
};

const fmtTime = (ms: number) =>
  new Date(ms).toLocaleString("en-US", { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: false });

function metricValue(r: ModelRun, m: MetricDef): number | null {
  const v = m.value ? m.value(r) : r.metrics[m.key];
  return v == null || Number.isNaN(v) ? null : v;
}

/** One row per pipeline build, one column per season: the shape the trend charts plot. */
function trendRows(builds: Build[], runs: ModelRun[], m: MetricDef): TrendRow[] {
  return builds.map((b, i) => {
    const row: TrendRow = { label: `#${i + 1} ${fmtTime(b.start)}` };
    for (const r of runs.filter((x) => x.buildId === b.runId)) row[r.season] = metricValue(r, m);
    return row;
  });
}

/** Parameters that differ from the previous run of the same model and season. */
function paramChanges(runs: ModelRun[]): Map<string, string[]> {
  const out = new Map<string, string[]>();
  const last = new Map<string, ModelRun>();
  for (const r of runs) {
    const key = `${r.model}|${r.season}`;
    const prev = last.get(key);
    if (prev) {
      const keys = new Set([...Object.keys(prev.params), ...Object.keys(r.params)]);
      out.set(r.runId, [...keys].filter((k) => prev.params[k] !== r.params[k]).map((k) => `${k}: ${prev.params[k] ?? "–"} → ${r.params[k] ?? "–"}`));
    }
    last.set(key, r);
  }
  return out;
}

function Stat({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="rounded-xl border border-slate-800 bg-slate-950/40 p-3">
      <p className="text-xs text-slate-400">{label}</p>
      <p className="mt-1 text-xl font-semibold tabular-nums text-slate-100">{value}</p>
      {hint && <p className="mt-0.5 truncate text-xs text-slate-500" title={hint}>{hint}</p>}
    </div>
  );
}

function RunsTable({ runs, changes }: { runs: ModelRun[]; changes: Map<string, string[]> }) {
  const shown = [...runs].reverse();
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-xs">
        <thead className="text-slate-400">
          <tr className="border-b border-slate-800">
            <th className="py-2 pr-3 font-medium">Started</th><th className="py-2 pr-3 font-medium">Model</th>
            <th className="py-2 pr-3 font-medium">Season</th><th className="py-2 pr-3 font-medium">Key metric</th>
            <th className="py-2 pr-3 font-medium">Settings changed</th><th className="py-2 pr-3 font-medium">Run id</th>
          </tr>
        </thead>
        <tbody className="text-slate-300">
          {shown.map((r) => {
            const key = r.model === "archetypes"
              ? `silhouette ${r.metrics.silhouette?.toFixed(3) ?? "–"}`
              : `λ ${r.metrics.network_lambda?.toFixed(0) ?? "–"} · SE ${r.metrics.true_impact_se_median?.toFixed(2) ?? "–"}`;
            const diff = changes.get(r.runId);
            return (
              <tr key={r.runId} className="border-b border-slate-800/60">
                <td className="py-2 pr-3 tabular-nums">{fmtTime(r.start)}</td>
                <td className="py-2 pr-3">{r.model === "archetypes" ? "Archetypes" : "Estimated impact"}</td>
                <td className="py-2 pr-3">{r.season}</td>
                <td className="py-2 pr-3 tabular-nums">{key}</td>
                <td className="py-2 pr-3">
                  {diff == null ? <span className="text-slate-500">first run</span>
                    : diff.length === 0 ? <span className="text-slate-500">none</span>
                    : <span className="text-amber-300">{diff.join("; ")}</span>}
                </td>
                <td className="py-2 pr-3 font-mono text-slate-500">{r.runId.slice(0, 8)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export default async function ModelsDashboard() {
  const data = await getMlflowData();
  if (!data.available) {
    return (
      <Card title="No model runs to show" subtitle={data.reason}>
        <p className="text-sm text-slate-400">Looked for the store at <code className="text-slate-300">{data.dbPath}</code>. Set NBA_MLFLOW_DB to read another file.</p>
      </Card>
    );
  }
  const { builds, runs, sweeps, versions } = data;
  const seasons = [...new Set(runs.map((r) => r.season))].sort();
  const latest = builds.at(-1);
  const changes = paramChanges(runs);

  const latestArch = new Map<string, ModelRun>();
  for (const r of runs) if (r.model === "archetypes") latestArch.set(r.season, r);
  const sweepRows: SweepRow[] = [];
  for (const s of seasons) {
    for (const p of sweeps[latestArch.get(s)?.runId ?? ""] ?? []) {
      let row = sweepRows.find((x) => x.k === p.k);
      if (!row) sweepRows.push((row = { k: p.k } as SweepRow));
      row[s] = p.silhouette;
    }
  }
  sweepRows.sort((a, b) => a.k - b.k);
  const chosen = Number([...latestArch.values()].at(-1)?.params.n_clusters ?? NaN);

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Pipeline builds tracked" value={String(builds.length)} hint={`${runs.length} model runs`} />
        <Stat label="Latest build" value={latest ? fmtTime(latest.start) : "–"} hint={latest?.status.toLowerCase()} />
        <Stat label="Archetype model versions" value={versions.length ? `v${versions.at(-1)!.version}` : "–"}
              hint={versions.length ? `${versions.length} registered · latest ${versions.at(-1)!.season ?? ""}` : "none registered"} />
        <Stat label="Seasons" value={String(seasons.length)} hint={seasons.join(", ")} />
      </div>

      {builds.length < 2 && (
        <p className="rounded-xl border border-slate-800 bg-slate-900/60 p-3 text-xs text-slate-400">
          Only one build so far. Trends appear after the next pipeline run.
        </p>
      )}

      {(["archetypes", "true_impact"] as const).map((kind) => (
        <Card key={kind} title={kind === "archetypes" ? "Archetypes (K-Means + PCA)" : "Estimated impact (network APM)"}
              subtitle="Each point is one pipeline build; each line is one season.">
          <div className="grid gap-6 md:grid-cols-2">
            {METRICS[kind].map((m) => (
              <div key={m.key}>
                <p className="text-sm font-medium text-slate-200">{m.label}</p>
                <p className="mb-2 text-xs text-slate-500">{m.help}</p>
                <MetricTrend rows={trendRows(builds, runs.filter((r) => r.model === kind), m)} seasons={seasons} digits={m.digits ?? 3} />
              </div>
            ))}
          </div>
        </Card>
      ))}

      <Card title="Is the number of clusters right?" subtitle="Silhouette score for every k from the latest run of each season. A clear peak away from the dashed line suggests changing N_CLUSTERS.">
        {sweepRows.length ? <KSweep rows={sweepRows} seasons={seasons} chosen={Number.isNaN(chosen) ? null : chosen} />
          : <p className="text-sm text-slate-400">No sweep logged yet.</p>}
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Data versions" subtitle="Iceberg snapshot of each silver table the latest build trained on.">
          {latest && Object.keys(latest.snapshots).length ? (
            <ul className="space-y-1 text-xs">
              {Object.entries(latest.snapshots).map(([t, s]) => (
                <li key={t} className="flex justify-between gap-3 border-b border-slate-800/60 py-1.5">
                  <span className="text-slate-300">{t}</span><span className="font-mono text-slate-500">{s}</span>
                </li>
              ))}
            </ul>
          ) : <p className="text-sm text-slate-400">No snapshot tags on the latest build.</p>}
        </Card>
        <Card title="Registered model: nba-archetypes" subtitle="Each version is a fitted scaler + K-Means for one season.">
          <ul className="space-y-1 text-xs">
            {[...versions].reverse().map((v) => (
              <li key={v.version} className="flex justify-between gap-3 border-b border-slate-800/60 py-1.5">
                <span className="text-slate-300">v{v.version} · {v.season ?? "?"}</span>
                <span className="tabular-nums text-slate-500">{fmtTime(v.created)}</span>
              </li>
            ))}
          </ul>
        </Card>
      </div>

      <Card title="Run history" subtitle="Newest first. Settings that changed since the previous run of the same model and season are highlighted.">
        <RunsTable runs={runs} changes={changes} />
      </Card>

      <p className="text-xs text-slate-500">
        Read from <code>{data.dbPath}</code>. For full detail run <code>mlflow ui --backend-store-uri sqlite:///lake/mlflow.db</code> from the repo root.
      </p>
    </div>
  );
}
