import "server-only";
import { Pool } from "pg";
import { connectionConfig } from "./db-config";

/**
 * Read-only access to the `gold` schema built by the Python pipeline, on Neon or any other Postgres.
 * Use the least-privilege `nba_app` role (see ../sql/neon_roles.sql) for NEON_DATABASE_URL.
 * All queries are tagged templates, so values are always sent as bind parameters.
 */
let pool: Pool | undefined;

function getPool(): Pool {
  if (!pool) {
    pool = new Pool({
      ...connectionConfig(process.env.NEON_DATABASE_URL),
      max: 5, // gold is cached, so few queries run at once, and each server instance has its own pool
      idleTimeoutMillis: 10_000,
      connectionTimeoutMillis: 10_000,
    });
    // An idle connection the server closes (Neon suspends when unused) must not crash the process
    pool.on("error", (e) => console.error("idle database connection lost:", e.message));
  }
  return pool;
}

/** The pool is created on first use so builds and tests don't need database credentials. */
export async function sql(strings: TemplateStringsArray, ...values: unknown[]): Promise<Record<string, unknown>[]> {
  const text = strings.reduce((query, part, i) => `${query}$${i}${part}`);
  return (await getPool().query(text, values)).rows;
}
