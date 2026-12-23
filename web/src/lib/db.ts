import "server-only";
import { neon } from "@neondatabase/serverless";

/**
 * Read-only access to the Neon `gold` schema built by the Python pipeline.
 * Use the least-privilege `nba_app` role (see ../sql/neon_roles.sql) for NEON_DATABASE_URL.
 * All queries are tagged templates, so values are always sent as bind parameters.
 */
function connectionString(): string {
  const raw = process.env.NEON_DATABASE_URL;
  if (!raw) throw new Error("NEON_DATABASE_URL is not set");
  const url = new URL(raw);
  if (!["postgres:", "postgresql:"].includes(url.protocol)) throw new Error("NEON_DATABASE_URL must be a postgres URL");
  if (!["require", "verify-ca", "verify-full"].includes(url.searchParams.get("sslmode") ?? "")) {
    url.searchParams.set("sslmode", "require");
  }
  return url.toString();
}

export const sql = neon(connectionString());
