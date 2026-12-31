import "server-only";
import { cacheLife, cacheTag } from "next/cache";
import { getArchetypeMix, getGames, getImpact, getProfile, getShotZones } from "./data";
import { describe, describeComparison, type Evidence } from "./describe";
import { enrichImpact } from "./impact";
import { unsupportedNumbers } from "./report-check";

/** unverified: numbers in the text that are not in the data it was written from (normally none) */
export type Report = { text: string; unverified: string[] };

// Tried in order; the lite model is a fallback when the main one is overloaded (503) or rate limited (429).
const GEMINI_MODELS = ["gemini-flash-latest", "gemini-flash-lite-latest"];
const geminiUrl = (model: string) => `https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent`;

export class ReportError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

/** Validates inputs outside the cache so callers get precise errors (errors don't cross "use cache"). */
export async function generateReport(season: string, a: number, b: number): Promise<Report> {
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
            generationConfig: { temperature: 0.4, maxOutputTokens: 8192 },
          }),
          signal: AbortSignal.timeout(30_000),
        });
      } catch (e) {
        failures.push(`${model}: ${e instanceof Error ? e.name : "network error"}`);
        break; // a hung model rarely recovers on retry: move to the fallback
      }
      if (res.ok) {
        const data = (await res.json()) as { candidates?: { finishReason?: string; content?: { parts?: { text?: string }[] } }[] };
        const text = data.candidates?.[0]?.content?.parts?.map((p) => p.text ?? "").join("").trim();
        const reason = data.candidates?.[0]?.finishReason;
        if (text && reason !== "MAX_TOKENS") return text; // a report cut off mid-sentence is not a report
        failures.push(`${model}: ${text ? "cut off" : "empty response"}`);
        break;
      }
      failures.push(`${model}: HTTP ${res.status}`);
      if (res.status !== 429 && res.status !== 503) break;
      await new Promise((r) => setTimeout(r, 1500 * (attempt + 1)));
    }
  }
  throw new Error(`Gemini unavailable (${failures.join("; ")})`);
}

async function getEvidence(season: string, id: number): Promise<Evidence> {
  const [impact, mix, zones, games] = await Promise.all([
    getImpact(season), getArchetypeMix(season, id), getShotZones(season, id), getGames(season, id),
  ]);
  return { impact: enrichImpact(impact).find((r) => r.player_id === id), mix, zones, games };
}

/**
 * The prompt is built only from gold-layer numbers looked up by validated IDs: no user text reaches the model.
 * Successful reports are cached per (season, a, b) for a day to limit API spend; failures are not cached.
 */
async function cachedReport(season: string, a: number, b: number): Promise<Report> {
  "use cache";
  cacheLife("days");
  cacheTag("gold", "report");
  const [pa, pb, ea, eb] = await Promise.all([
    getProfile(season, a), getProfile(season, b), getEvidence(season, a), getEvidence(season, b),
  ]);
  if (!pa || !pb) throw new Error("profile missing");

  const data = [describe(pa, ea), describe(pb, eb), describeComparison(pa, pb, ea, eb)].filter(Boolean).join("\n\n");
  const prompt = `You are an NBA scout writing for a front office. Compare the two players using ONLY the data below (${season} season).

Write these six sections, each starting with its heading on its own line exactly as shown, followed by one paragraph of two or three plain sentences:
## Bottom line
## Playing style
## Shot selection
## Impact
## Recent form
## Best fit

Rules:
- Support each point with numbers copied from the data. Do not calculate new numbers, such as differences, and do not add facts from memory.
- Interpret the numbers: say what they mean on the court instead of listing them.
- Estimated impact is an estimate with a range. If the comparison says it is too close to call, say so and do not name a leader.
- Recent form covers few games, so call it a sign and not a trend. If something is not available, say so briefly.
- "Best fit" means the kind of lineup and role where each player helps most.
- No bullet points, tables or bold text.

${data}`;
  const first = checked(await callGemini(prompt), data);
  if (first.unverified.length === 0) return first;
  // One more try with the problem named; keep whichever has fewer numbers that are not in the data
  try {
    const retry = checked(await callGemini(`${prompt}\n\nA previous draft used these numbers, which are not in the data: ${first.unverified.join(", ")}. Do not use them.`), data);
    return retry.unverified.length < first.unverified.length ? retry : first;
  } catch {
    return first;
  }
}

const checked = (text: string, data: string): Report => ({ text, unverified: unsupportedNumbers(text, data) });
