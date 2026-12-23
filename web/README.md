# NBA Scout Pro — web

The Next.js 16 (App Router, Cache Components) and Tailwind CSS v4 front end for NBA Scout Pro. It reads the Neon `gold` schema that the Python pipeline publishes (`python -m pipeline run` in the repo root).

## Run locally
```bash
cp .env.example .env.local   # then fill in the values
npm install
npm run dev                  # http://localhost:3000
```

| Variable | Purpose |
|---|---|
| `NEON_DATABASE_URL` | Neon connection string. Use the read-only `nba_app` role from `../sql/neon_roles.sql`. |
| `GEMINI_API_KEY` | Server-only key for the AI scouting report. Optional: without it the report returns 503. |

## How it works
- `src/lib/data.ts`: server-only gold queries, cached with `"use cache"` for hours (tag `gold`). Values are always sent as bind parameters.
- `src/components/Dashboard.tsx`: validates `?season=&a=&b=` with zod and falls back to defaults, then renders the comparison.
- Charts: a percentile radar, box-score bars (per game or per 36), SVG shot charts from `gold.player_shot_bins` and `player_shot_zones`, and the archetype map from `gold.player_archetypes`.
- `POST /api/report`: same-origin only, rate limited, strict zod body (`season`, `a`, `b`). The prompt is built from gold data, not user text. It tries Gemini models in order with timeouts and caches successful reports for a day.

## Security
- A CSP, `X-Frame-Options: DENY`, `nosniff`, HSTS, and a referrer and permissions policy are set in `next.config.ts`.
- Secrets live only in server modules (`import "server-only"`). Nothing is exposed with a `NEXT_PUBLIC_` prefix.
- Images are limited to `cdn.nba.com/headshots/**`.
