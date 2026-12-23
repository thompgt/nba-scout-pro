import "server-only";
import { cacheLife, cacheTag } from "next/cache";
import { getProfile } from "./data";
import { PERCENTILE_LABELS, type Profile } from "./types";

const GEMINI_MODEL = "gemini-flash-latest";
const GEMINI_URL = `https://generativelanguage.googleapis.com/v1beta/models/${GEMINI_MODEL}:generateContent`;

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

/**
 * The prompt is built only from gold-layer numbers looked up by validated IDs: no user text reaches the model.
 * Reports are cached per (season, a, b) for a day to limit API spend.
 */
export async function generateReport(season: string, a: number, b: number): Promise<string> {
  "use cache";
  cacheLife("days");
  cacheTag("gold", "report");

  const key = process.env.GEMINI_API_KEY;
  if (!key) throw new ReportError("AI reports are not configured", 503);
  const [pa, pb] = await Promise.all([getProfile(season, a), getProfile(season, b)]);
  if (!pa || !pb) throw new ReportError("Player not found for this season", 404);

  const prompt = `You are an elite NBA general manager and quantitative scout. Using ONLY the data below (${season} season), write exactly two short paragraphs:
1. Tactical playstyle assessment: contrast their strengths and on-court trade-offs.
2. Strategic fit: the roster construction or scheme where each player maximizes value.
Be objective and cite the numbers. Do not invent statistics that are not listed.

${describe(pa)}

${describe(pb)}`;

  const res = await fetch(GEMINI_URL, {
    method: "POST",
    headers: { "content-type": "application/json", "x-goog-api-key": key },
    body: JSON.stringify({
      contents: [{ role: "user", parts: [{ text: prompt }] }],
      generationConfig: { temperature: 0.4, maxOutputTokens: 2048 },
    }),
    signal: AbortSignal.timeout(45_000),
  });
  if (!res.ok) throw new ReportError(`AI provider error (${res.status})`, 502);
  const data = (await res.json()) as { candidates?: { content?: { parts?: { text?: string }[] } }[] };
  const text = data.candidates?.[0]?.content?.parts?.map((p) => p.text ?? "").join("").trim();
  if (!text) throw new ReportError("AI provider returned an empty report", 502);
  return text;
}
