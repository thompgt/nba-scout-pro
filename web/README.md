# NBA Scout Pro — web

The Next.js 16 (App Router, Cache Components) and Tailwind CSS v4 front end for NBA Scout Pro. It reads the Neon `gold` schema that the Python pipeline publishes (`python -m pipeline run` in the repo root).

## Run locally
```bash
cp .env.example .env.local   # then fill in the values
npm install
npm run dev                  # http://localhost:3000
npm run lint && npm run typecheck && npm test   # the checks CI runs
```

| Variable | Purpose |
|---|---|
| `NEON_DATABASE_URL` | Postgres connection string (Neon, or any other Postgres 17). Use the read-only `nba_app` role from `../sql/neon_roles.sql`. |
| `GEMINI_API_KEY` | Server-only key for the AI scouting report. Optional: without it the report returns 503. |
| `NBA_REVALIDATE_SECRET` | Optional. Any long random string, the same one the pipeline has. Without it, pages refresh within hours of a publish instead of straight away. |
| `NBA_MLFLOW_DB` | Optional. Path to the pipeline's MLflow store for the Models tab. Default: `../lake/mlflow.db`. |
| `NEXT_PUBLIC_MODELS_TAB` | Optional. Set to `1` to show the Models tab in a production build (`next start`). It is always shown in `next dev`. Not a secret. |

## How it works
- `src/lib/data.ts`: server-only gold queries, cached with `"use cache"` for hours (tag `gold`). Values are always sent as bind parameters.
- `POST /api/revalidate`: clears that cache. The pipeline calls it after each publish with `Authorization: Bearer $NBA_REVALIDATE_SECRET`.
- `src/components/Dashboard.tsx`: validates `?season=&a=&b=` with zod and falls back to defaults, then renders the comparison.
- Charts: a percentile radar, box-score bars (per game or per 36), SVG shot charts from `gold.player_shot_bins` and `player_shot_zones`, the archetype map from `gold.player_archetypes`, and an archetype mix card (stacked bars and style overlap) from `gold.player_archetype_mix`.
- **Recent form** (`src/lib/form.ts`): a dot per game and a rolling 10-game line from `gold.player_game_form`. The line includes the current game; the published `*_l10` columns leave it out because they are model inputs.
- **Similar players** (`src/lib/similar.ts`): the five closest players in the season on nine usage stats put on one scale. Shooting efficiency is left out, because this compares roles, not quality.
- **Explorer tab** (`/explore`): ranks and filters qualified players by any metric in `src/lib/metrics.ts`, or averages them by team or archetype. Only listed metrics are accepted, and each says what its averages are weighted by, so group rates equal total makes over total attempts. The whole view is in the URL.
- **Models tab** (`/models`, developer tool): reads the pipeline's local MLflow store directly with Node's built-in `node:sqlite` (read-only, no MLflow server needed) and shows how the archetype and true-impact models changed across pipeline builds: metric trends per season, the silhouette sweep against the cluster count in use, the Iceberg snapshots the latest build trained on, registered `nba-archetypes` versions, and run history with changed settings highlighted. Shown in `next dev`; hidden (404) in production builds unless `NEXT_PUBLIC_MODELS_TAB=1`. Code: `src/lib/mlflow.ts`, `src/components/models/`.
- `POST /api/report`: same-origin only, rate limited, strict zod body (`season`, `a`, `b`). The prompt is built from gold data, not user text (`src/lib/describe.ts`), and says so when something is missing. If the impact gap is inside the margin of error, the model is told to call it a tie. Numbers in the report that aren't in the data trigger one retry, then a warning under the report (`src/lib/report-check.ts`); the check can't tell whether a real number is used in the right place. It tries Gemini models in order with timeouts and caches successful reports for a day.

## Security
- A CSP, `X-Frame-Options: DENY`, `nosniff`, HSTS, and a referrer and permissions policy are set in `next.config.ts`.
- The database connection always uses TLS and checks the certificate. Only a local database can opt out, with `sslmode=disable`.
- Secrets live only in server modules (`import "server-only"`). No secret uses a `NEXT_PUBLIC_` prefix (the only one, `NEXT_PUBLIC_MODELS_TAB`, is an on/off flag).
- Images are limited to `cdn.nba.com/headshots/**`.
