const LOCAL_HOSTS = ["localhost", "127.0.0.1", "[::1]"];

/** Connection settings for `pg`. TLS with a verified certificate is always on, except for a database on this machine
 *  or in the same Compose network (a host name without a dot) that asks for sslmode=disable. */
export function connectionConfig(raw: string | undefined) {
  if (!raw) throw new Error("NEON_DATABASE_URL is not set");
  const url = new URL(raw);
  if (!["postgres:", "postgresql:"].includes(url.protocol)) throw new Error("NEON_DATABASE_URL must be a postgres URL");
  const local = LOCAL_HOSTS.includes(url.hostname) || !url.hostname.includes(".");
  const ssl = local && url.searchParams.get("sslmode") === "disable" ? false : { rejectUnauthorized: true };
  // pg would let these parameters in the URL override `ssl`
  for (const p of [...url.searchParams.keys()]) if (p.startsWith("ssl") || p === "uselibpqcompat") url.searchParams.delete(p);
  return { connectionString: url.toString(), ssl };
}
