import assert from "node:assert/strict";
import { test } from "node:test";
import { connectionConfig } from "./db-config.ts";

const TLS = { rejectUnauthorized: true };

test("TLS cannot be turned off for a remote database", () => {
  for (const query of ["", "?sslmode=disable", "?sslmode=no-verify", "?sslmode=require&sslrootcert=x"]) {
    const { ssl, connectionString } = connectionConfig(`postgresql://u:p@ep-x.neon.tech/db${query}`);
    assert.deepEqual(ssl, TLS);
    assert.doesNotMatch(connectionString, /ssl/);
  }
});

test("a local database can opt out, but only by asking", () => {
  for (const host of ["localhost:5432", "127.0.0.1", "[::1]", "db"]) {
    assert.equal(connectionConfig(`postgresql://u:p@${host}/db?sslmode=disable`).ssl, false);
    assert.deepEqual(connectionConfig(`postgresql://u:p@${host}/db`).ssl, TLS);
  }
});

test("other settings are kept and other databases refused", () => {
  assert.match(connectionConfig("postgresql://u:p@h.x/db?channel_binding=require").connectionString, /channel_binding=require/);
  assert.throws(() => connectionConfig("mysql://u:p@h/db"));
  assert.throws(() => connectionConfig(undefined));
});
