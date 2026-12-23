# NBA Scout Pro 🏀

An end-to-end NBA Player Analytics & Comparison application. 

## Features
- **Data Engineering:** Automated extraction of live player statistics and shot telemetry using the `nba_api`, with ingestion into a cloud-hosted Neon PostgreSQL database.
- **Machine Learning Engine:** Calculates league-wide percentiles and performs Principal Component Analysis (PCA) with K-Means clustering to map players into distinct NBA archetypes.
- **AI Executive Analyst:** Integrates with Google Gemini to generate comprehensive, context-aware scouting reports comparing two selected players.
- **Web App (Next.js + Tailwind):** [`web/`](web/README.md) has a fast, cached comparison dashboard (team-filtered, searchable player picker, percentile radar, box score, SVG shot charts, archetype map, AI report) and a **True Impact** tab (causal player impact via propensity score matching and double ML) served from the Neon gold schema.
- **Legacy Dashboard:** the original Streamlit UI (`app.py`), also switched to read the gold tables.

## Visualizations

### Scoring Distribution
![Scoring Distribution](scoring_dist.png)

### NBA Archetypes (PCA Clustering)
![NBA Archetypes](archetypes.png)

## Getting Started

1. Clone the repository.
2. Install dependencies: `pip install -r requirements.txt`
3. Configure your `.env` with `NEON_DATABASE_URL` and `GEMINI_API_KEY`.
4. Build and publish the gold tables: `python -m pipeline run` (see **Data Pipeline** below)
5. Start the web app: `cd web && npm install && npm run dev` (see [web/README.md](web/README.md)), or the legacy Streamlit app with `streamlit run app.py`.

## Data Pipeline (Medallion Lakehouse)

A free, local-first pipeline that serves gold tables to Neon. Every component is open source, except the Neon free tier.

```
nba_api ──► BRONZE  lake/bronze/<endpoint>/season=YYYY-YY/ingested_at=<ts>.parquet   raw, append-only Parquet
        ──► SILVER  Iceberg  silver.player_season_base | player_season_advanced | player_game_logs | shots
                    typed + deduplicated, Pandera-validated, partitioned by season
        ──► GOLD    dbt-duckdb models + tests ──► Iceberg  gold.player_season_profile
                                                           gold.player_season_percentiles
                                                           gold.player_game_form
                                                           gold.player_shot_bins / player_shot_zones
                    + pipeline/archetypes.py (K-Means + PCA) ──► gold.player_archetypes
                    + pipeline/impact.py (PSM + double ML)   ──► gold.player_true_impact
        ──► NEON    Postgres schema `gold` (all seven tables) ──► Next.js web app
```

| Layer | Tools |
|---|---|
| Ingestion | `nba_api`, with retries, timeouts and polite rate limiting |
| Storage | Parquet (bronze), Apache Iceberg via `pyiceberg` with a SQLite catalog (silver/gold) |
| Quality | Pandera contracts on silver; dbt tests on gold (uniqueness, relationships, ranges, no look-ahead leakage) |
| Transform | dbt-core + dbt-duckdb |
| Serving | Neon Postgres |

**Seasons:** by default the pipeline ingests the **two most recent seasons that have data**, walking back from the current season. Seasons that haven't started return no rows and are skipped.

### Gold tables
- `player_season_profile`: per-game and pace-adjusted per-100-possession rates, advanced metrics, and an `is_qualified` small-sample flag (≥10 GP, ≥10 MPG).
- `player_season_percentiles`: within-season percentiles (0–100) among qualified players.
- `player_game_form`: rolling 10-game form features that use **only prior games**, so they are safe as ML features.
- `player_shot_bins` / `player_shot_zones`: a 2 ft half-court shot grid and zone splits from every field-goal attempt (one `nba_api` call per team per season).
- `player_archetypes`: K-Means archetypes and 2D PCA coordinates per season, built in Python after dbt.
- `player_true_impact`: the causal effect of a player playing on his team's game margin, adjusted for the supporting cast that played (teammates' season Game Score, top-3 teammates available), the opponent (talent available, leave-one-out margin) and the schedule (home, rest, back-to-back, playoffs). It is estimated two ways: propensity score matching (ATE with a bootstrap interval and balance diagnostics) and double ML (partially linear, cross-fitted gradient boosting). Players need at least 5 missed and 10 played games for an estimate. It adds about 6 minutes per season to `pipeline gold`.

### Run it
```bash
python -m venv .venv && .venv/Scripts/pip install -r requirements-pipeline.txt   # Windows path; use .venv/bin on macOS/Linux
python -m pipeline run                  # ingest -> silver -> gold -> publish to Neon
python -m pipeline run --no-publish     # keep everything local
python -m pipeline run --season 2024-25 # specific season(s)
python -m pipeline gold                 # rebuild gold from existing silver (no API calls)
python -m pipeline publish              # republish gold to Neon
python -m pytest                        # offline tests (synthetic data, no network)
```
Data lives in `lake/` (git-ignored). Set `NBA_LAKE_ROOT` to move it.

### Security
- Secrets come only from environment variables (`.env` is git-ignored). Connection strings are never logged.
- TLS is enforced for Neon (`sslmode=require` is added if missing).
- Use least-privilege roles from [`sql/neon_roles.sql`](sql/neon_roles.sql): `nba_pipeline` writes `gold` through `NEON_PIPELINE_DATABASE_URL`, and the app reads it with the read-only `nba_app` through `NEON_DATABASE_URL`.
- Seasons are strictly validated, and lake paths can't escape the lake root. Table names come from a fixed allowlist, and inserts are parameterized.
- Writes are atomic: bronze uses temp-file-then-rename, Iceberg commits a snapshot per write, and Neon loads into a staging table and swaps it in one transaction.
- Dependencies are pinned. CI runs the tests with read-only permissions and no credentials.
