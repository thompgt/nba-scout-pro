import "server-only";
import { cacheLife, cacheTag } from "next/cache";
import { getProfile } from "./data";
import { PERCENTILE_LABELS, type Profile } from "./types";

// Tried in order; the lite model is a fallback when the main one is overloaded (503) or rate limited (429).
const GEMINI_MODELS = ["gemini-flash-latest", "gemini-flash-lite-latest"];
const geminiUrl = (model: string) => `https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent`;

function describe(p: Profile): string {
  const pctl = Object.entries(PERCENTILE_LABELS)
    .map(([k, label]) => `${label} ${Math.round(p.percentiles?.[k] ?? 0)}th`)
    .join(", ");
  return [
    `### ${p.player_name} (${p.team_abbreviation}, ${p.archetype ?? "unclassified"})`,
    `- ${p.gp} GP, ${p.mpg.toFixed(1)} MPG; ${p.pts_pg} PTS, ${p.reb_pg} REB, ${p.ast_pg} AST, ${p.stl_pg} STL, ${p.blk_pg} BLK per game`,
    `- TS% ${((p.ts_pct ?? 0) * 100).toFixed(1)}, USG% ${((p.usg_pct ?? 0) * 100).toFixed(1)}, net rating ${p.net_rating ?? "n/a"}`,
    `- League percentiles: ${pctl}`,
  ].join("\n");
}

export class ReportError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

/** Validates inputs outside the cache so callers get precise errors (errors don't cross "use cache"). */
export async function generateReport(season: string, a: number, b: number): Promise<string> {
  if (!process.env.GEMINI_API_KEY) throw new ReportError("AI reports are not configured", 503);
  const [pa, pb] = await Promise.all([getProfile(season, a), getProfile(season, b)]);
  if (!pa || !pb) throw new ReportError("Player not found for this season", 404);
  try {
    return await cachedReport(season, a, b);
  } catch (e) {
    console.error("gemini failed:", e instanceof Error ? e.message : e);
    throw new ReportError("The AI provider is busy right now. Please try again shortly.", 502);
  }
}

async function callGemini(prompt: string): Promise<string> {
  const failures: string[] = [];
  for (const model of GEMINI_MODELS) {
    for (let attempt = 0; attempt < 2; attempt++) {
      let res: Response;
      try {
        res = await fetch(geminiUrl(model), {
          method: "POST",
          headers: { "content-type": "application/json", "x-goog-api-key": process.env.GEMINI_API_KEY! },
          body: JSON.stringify({
            contents: [{ role: "user", parts: [{ text: prompt }] }],
            generationConfig: { temperature: 0.4, maxOutputTokens: 2048 },
          }),
          signal: AbortSignal.timeout(20_000),
        });
      } catch (e) {
        failures.push(`${model}: ${e instanceof Error ? e.name : "network error"}`);
        break; // a hung model rarely recovers on retry: move to the fallback
      }
      if (res.ok) {
        const data = (await res.json()) as { candidates?: { content?: { parts?: { text?: string }[] } }[] };
        const text = data.candidates?.[0]?.content?.parts?.map((p) => p.text ?? "").join("").trim();
        if (text) return text;
        failures.push(`${model}: empty response`);
        break;
      }
      failures.push(`${model}: HTTP ${res.status}`);
      if (res.status !== 429 && res.status !== 503) break;
      await new Promise((r) => setTimeout(r, 1500 * (attempt + 1)));
    }
  }
  throw new Error(`Gemini unavailable (${failures.join("; ")})`);
}

/**
 * The prompt is built only from gold-layer numbers looked up by validated IDs: no user text reaches the model.
 * Successful reports are cached per (season, a, b) for a day to limit API spend; failures are not cached.
 */
async function cachedReport(season: string, a: number, b: number): Promise<string> {
  "use cache";
  cacheLife("days");
  cacheTag("gold", "report");
  const [pa, pb] = await Promise.all([getProfile(season, a), getProfile(season, b)]);
  if (!pa || !pb) throw new Error("profile missing");

  const prompt = `You are an elite NBA general manager and quantitative scout. Using ONLY the data below (${season} season), write exactly two short paragraphs:
1. Tactical playstyle assessment: contrast their strengths and on-court trade-offs.
2. Strategic fit: the roster construction or scheme where each player maximizes value.
Be objective and cite the numbers. Do not invent statistics that are not listed.

${describe(pa)}

${describe(pb)}`;
  return callGemini(prompt);
}
