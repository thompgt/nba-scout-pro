import { generateReport, ReportError } from "@/lib/report";
import { reportRequestSchema } from "@/lib/validation";

const MAX_BODY_BYTES = 512;
const WINDOW_MS = 60_000;
const MAX_PER_WINDOW = 6;
const hits = new Map<string, number[]>(); // best-effort per-instance limiter; use a shared store (e.g. Redis) at scale

function rateLimited(ip: string): boolean {
  const now = Date.now();
  const recent = (hits.get(ip) ?? []).filter((t) => now - t < WINDOW_MS);
  recent.push(now);
  hits.set(ip, recent);
  if (hits.size > 10_000) hits.clear();
  return recent.length > MAX_PER_WINDOW;
}

const error = (message: string, status: number) => Response.json({ error: message }, { status });

export async function POST(request: Request) {
  // Same-origin only: reject cross-site calls that would spend our AI quota.
  const origin = request.headers.get("origin");
  const host = request.headers.get("x-forwarded-host") ?? request.headers.get("host");
  if (!origin || !host || new URL(origin).host !== host) return error("Forbidden", 403);
  if (!request.headers.get("content-type")?.startsWith("application/json")) return error("Expected JSON", 415);

  const ip = request.headers.get("x-forwarded-for")?.split(",")[0]?.trim() || "local";
  if (rateLimited(ip)) return error("Too many requests, try again in a minute", 429);

  const body = await request.text();
  if (body.length > MAX_BODY_BYTES) return error("Request too large", 413);
  let json: unknown;
  try {
    json = JSON.parse(body);
  } catch {
    return error("Invalid JSON", 400);
  }
  const parsed = reportRequestSchema.safeParse(json);
  if (!parsed.success) return error("Invalid request", 400);

  try {
    const { season, a, b } = parsed.data;
    return Response.json({ report: await generateReport(season, a, b) });
  } catch (e) {
    if (e instanceof ReportError) return error(e.message, e.status);
    console.error("report generation failed", e instanceof Error ? e.message : e);
    return error("Report generation failed", 500);
  }
}
