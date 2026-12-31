import { z } from "zod";
import { METRIC_KEYS } from "./metrics";

export const seasonSchema = z.string().regex(/^\d{4}-\d{2}$/, "season must look like 2025-26");
export const playerIdSchema = z.coerce.number().int().positive().max(1e10);

/** URL search params are untrusted: anything invalid falls back to defaults instead of reaching the DB. */
export const searchSchema = z.object({
  season: seasonSchema.optional().catch(undefined),
  a: playerIdSchema.optional().catch(undefined),
  b: playerIdSchema.optional().catch(undefined),
});

export const reportRequestSchema = z.object({ season: seasonSchema, a: playerIdSchema, b: playerIdSchema }).strict();

export const impactSearchSchema = z.object({
  season: seasonSchema.optional().catch(undefined),
  team: z.string().regex(/^[A-Z]{2,4}$/).optional().catch(undefined),
  p: playerIdSchema.optional().catch(undefined),
});

const metricSchema = z.enum(METRIC_KEYS);
export const exploreSearchSchema = z.object({
  season: seasonSchema.optional().catch(undefined),
  m: metricSchema.catch("pts_per100"),
  by: z.enum(["player", "team", "archetype"]).catch("player"),
  order: z.enum(["desc", "asc"]).optional().catch(undefined),
  team: z.string().regex(/^[A-Z]{2,4}$/).optional().catch(undefined),
  arch: z.string().max(40).optional().catch(undefined),
  mpg: z.coerce.number().min(0).max(48).catch(0),
  fm: metricSchema.optional().catch(undefined),
  fop: z.enum(["min", "max"]).catch("min"),
  // an empty string would coerce to 0, which is a real threshold
  fv: z.string().trim().min(1).transform(Number).pipe(z.number().min(-1000).max(1000)).optional().catch(undefined),
});
