import "server-only";
import { existsSync } from "node:fs";
import path from "node:path";
import { connection } from "next/server";

/**
 * Read-only access to the pipeline's local MLflow store (`lake/mlflow.db`, written by pipeline/tracking.py).
 * A developer tool: enabled in `next dev`, or anywhere with NEXT_PUBLIC_MODELS_TAB=1. It reads the SQLite file
 * directly with Node's built-in driver, so no MLflow server needs to run. Queries are fixed SQL with bound
 * parameters only.
 */
export const EXPERIMENT = "nba-scout-gold";
export const REGISTERED_MODEL = "nba-archetypes";

export function modelsTabEnabled(): boolean {
  return process.env.NODE_ENV !== "production" || process.env.NEXT_PUBLIC_MODELS_TAB === "1";
}

export function mlflowDbPath(): string {
  // Runtime path chosen by the developer, not a bundled asset: keep Turbopack from tracing it.
  return path.resolve(/*turbopackIgnore: true*/ process.env.NBA_MLFLOW_DB ?? path.join(process.cwd(), "..", "lake", "mlflow.db"));
}

export type ModelKind = "archetypes" | "true_impact";

export type ModelRun = {
  runId: string;
  buildId: string | null;
  model: ModelKind;
  season: string;
  start: number; // epoch ms
  status: string;
  metrics: Record<string, number>;
  params: Record<string, string>;
};

export type Build = {
  runId: string;
  start: number;
  end: number | null;
  status: string;
  snapshots: Record<string, string>; // silver table -> Iceberg snapshot id
  rows: Record<string, number>; // gold table -> row count
};

export type SweepPoint = { k: number; silhouette: number };
export type ModelVersion = { version: number; created: number; runId: string | null; season: string | null };

export type MlflowData =
  | { available: false; reason: string; dbPath: string }
  | { available: true; dbPath: string; builds: Build[]; runs: ModelRun[]; sweeps: Record<string, SweepPoint[]>; versions: ModelVersion[] };

type Row = Record<string, unknown>;

/** Node's built-in SQLite driver, loaded without its one-time "experimental" warning (shown as an error by the dev overlay). */
async function loadSqlite() {
  const emit = process.emitWarning;
  process.emitWarning = ((w: string | Error, ...rest: unknown[]) => {
    if (String(w).includes("SQLite is an experimental feature")) return;
    return (emit as (...a: unknown[]) => void).call(process, w, ...rest);
  }) as typeof process.emitWarning;
  try {
    return await import("node:sqlite");
  } finally {
    process.emitWarning = emit;
  }
}

export async function getMlflowData(): Promise<MlflowData> {
  await connection(); // the local file changes between pipeline runs: always read it at request time
  const dbPath = mlflowDbPath();
  if (!existsSync(dbPath)) {
    return { available: false, dbPath, reason: "No MLflow store yet. Run the pipeline (python -m pipeline gold) to create it." };
  }
  const { DatabaseSync } = await loadSqlite();
  const db = new DatabaseSync(dbPath, { readOnly: true });
  try {
    const exp = db.prepare("select experiment_id from experiments where name = ? and lifecycle_stage = 'active'").get(EXPERIMENT) as Row | undefined;
    if (!exp) return { available: false, dbPath, reason: `The store has no "${EXPERIMENT}" experiment yet.` };
    const expId = exp.experiment_id as number;

    const runRows = db.prepare(
      "select run_uuid, start_time, end_time, status from runs where experiment_id = ? and lifecycle_stage = 'active' order by start_time",
    ).all(expId) as Row[];
    const tags = new Map<string, Record<string, string>>();
    const params = new Map<string, Record<string, string>>();
    const metrics = new Map<string, Record<string, number>>();
    const scope = "run_uuid in (select run_uuid from runs where experiment_id = ? and lifecycle_stage = 'active')";
    for (const r of db.prepare(`select run_uuid, key, value from tags where ${scope}`).all(expId) as Row[]) {
      (tags.get(r.run_uuid as string) ?? tags.set(r.run_uuid as string, {}).get(r.run_uuid as string)!)[r.key as string] = String(r.value);
    }
    for (const r of db.prepare(`select run_uuid, key, value from params where ${scope}`).all(expId) as Row[]) {
      (params.get(r.run_uuid as string) ?? params.set(r.run_uuid as string, {}).get(r.run_uuid as string)!)[r.key as string] = String(r.value);
    }
    for (const r of db.prepare(`select run_uuid, key, value from latest_metrics where is_nan = 0 and ${scope}`).all(expId) as Row[]) {
      (metrics.get(r.run_uuid as string) ?? metrics.set(r.run_uuid as string, {}).get(r.run_uuid as string)!)[r.key as string] = Number(r.value);
    }

    const builds: Build[] = [];
    const runs: ModelRun[] = [];
    for (const r of runRows) {
      const id = r.run_uuid as string;
      const t = tags.get(id) ?? {};
      if (t.model === "archetypes" || t.model === "true_impact") {
        runs.push({
          runId: id, buildId: t["mlflow.parentRunId"] ?? null, model: t.model, season: t.season ?? "?",
          start: Number(r.start_time), status: String(r.status), metrics: metrics.get(id) ?? {}, params: params.get(id) ?? {},
        });
      } else if (t["mlflow.runName"] === "gold") {
        const m = metrics.get(id) ?? {};
        builds.push({
          runId: id, start: Number(r.start_time), end: r.end_time == null ? null : Number(r.end_time), status: String(r.status),
          snapshots: Object.fromEntries(Object.entries(t).filter(([k]) => k.startsWith("snapshot.")).map(([k, v]) => [k.slice(9), v])),
          rows: Object.fromEntries(Object.entries(m).filter(([k]) => k.startsWith("rows.")).map(([k, v]) => [k.slice(5), v])),
        });
      }
    }

    const sweeps: Record<string, SweepPoint[]> = {};
    for (const r of db.prepare(
      `select run_uuid, step, value from metrics where key = 'sweep_silhouette' and is_nan = 0 and ${scope} order by step`,
    ).all(expId) as Row[]) {
      (sweeps[r.run_uuid as string] ??= []).push({ k: Number(r.step), silhouette: Number(r.value) });
    }

    const seasonOf = new Map(runs.map((r) => [r.runId, r.season]));
    const versions = (db.prepare(
      "select version, creation_time, run_id from model_versions where name = ? and current_stage != 'Deleted_Internal' order by version",
    ).all(REGISTERED_MODEL) as Row[]).map((v) => ({
      version: Number(v.version), created: Number(v.creation_time), runId: (v.run_id as string) ?? null,
      season: seasonOf.get(v.run_id as string) ?? null,
    }));
    return { available: true, dbPath, builds, runs, sweeps, versions };
  } finally {
    db.close();
  }
}
