import { z } from "zod";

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
