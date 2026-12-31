import { createHash, timingSafeEqual } from "node:crypto";
import { revalidateTag } from "next/cache";

const digest = (s: string) => createHash("sha256").update(s).digest();

/** Called by the pipeline after a publish, so pages show the new build on their next load. */
export async function POST(request: Request) {
  const secret = process.env.NBA_REVALIDATE_SECRET;
  if (!secret) return Response.json({ error: "Not configured" }, { status: 503 });
  const given = request.headers.get("authorization") ?? "";
  if (!timingSafeEqual(digest(given), digest(`Bearer ${secret}`))) {
    return Response.json({ error: "Unauthorized" }, { status: 401 });
  }
  revalidateTag("gold", { expire: 0 }); // drop it now: the default would serve the old build once more
  return Response.json({ revalidated: true });
}
