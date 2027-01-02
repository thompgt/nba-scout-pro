# NBA Scout Pro 🏀

## About

An end-to-end NBA analytics app for comparing players by shot charts, playing-style archetypes and impact ratings, from the data pipeline to a Next.js web app.

## Tech Stack

![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white)
![scikit-learn](https://img.shields.io/badge/scikit--learn-F7931E?style=for-the-badge&logo=scikitlearn&logoColor=white)
![pandas](https://img.shields.io/badge/pandas-150458?style=for-the-badge&logo=pandas&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)
![Google Gemini](https://img.shields.io/badge/Google%20Gemini-8E75B2?style=for-the-badge&logo=googlegemini&logoColor=white)

## Features
- **Data Engineering:** Automated extraction of live player statistics and shot telemetry using the `nba_api`, with ingestion into a cloud-hosted Neon PostgreSQL database.
- **Machine Learning Engine:** Calculates league-wide percentiles and performs Principal Component Analysis (PCA) with K-Means clustering to map players into distinct NBA archetypes, plus a PyTorch autoencoder that describes each player as a blend of those archetypes.
- **AI Executive Analyst:** Integrates with Google Gemini to generate six-part scouting reports comparing two players from their profile, style, shot zones, impact and recent form. Every number is checked against the data.
- **Web App (Next.js + Tailwind):** [`web/`](web/README.md) has a fast, cached comparison dashboard (team-filtered, searchable player picker, percentile radar, box score, recent form, similar players, SVG shot charts, archetype map, AI report), an **Estimated Impact** tab (each player's effect on team margin, adjusted for teammates and opponents) and an **Explorer** tab (rank and filter players by 22 metrics, or compare teams and archetypes), served from the Neon gold schema.
- **Legacy Dashboard:** the original Streamlit UI (`app.py`), also switched to read the gold tables.

## Roadmap
Planned upgrades (API, scouting agent, what-if archetypes, lineup data) are described in the [platform upgrade PRD](docs/PRD.md), with the build order in the [development plan](docs/PLAN.md). Phase 1 (database, publishing and Docker) is built, along with early versions of the form chart, similar players, explorer and new comparison report that read Neon directly.

## Visualizations

### Scoring Distribution
![Scoring Distribution](scoring_dist.png)

### NBA Archetypes (PCA Clustering)
![NBA Archetypes](archetypes.png)

## Getting Started

### Try it with Docker
No cloud account, API key or NBA data needed:

```bash
docker compose --profile core up --build   # then open http://localhost:3100
```

This starts Postgres and the web app, and fills the database by running the real pipeline on an invented season: 8 made-up teams and 96 made-up players (`pipeline/sample.py`). The first run downloads and builds the images, which takes several minutes. Later starts reuse the database; `docker compose --profile core down -v` deletes it.

| Setting (shell or `.env`) | Default | |
|---|---|---|
| `NBA_WEB_PORT` | 3100 | Web app, on this machine only |
| `NBA_DB_PORT` | 55432 | Postgres, on this machine only |
| `NBA_DB_PASSWORD` | `local` | Set it before the first start |
| `GEMINI_API_KEY` | none | Turns on the AI scouting report |

### Run it with real data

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
                    + pipeline/soft_archetypes.py (PyTorch) ──► gold.player_archetype_mix
                    + pipeline/impact.py (network APM + DML + IPW) ──► gold.player_true_impact
        ──► NEON    Postgres schema `gold` (all eight tables) ──► Next.js web app
```

| Layer | Tools |
|---|---|
| Ingestion | `nba_api`, with retries, timeouts and polite rate limiting |
| Storage | Parquet (bronze), Apache Iceberg via `pyiceberg` with a SQLite catalog (silver/gold) |
| Quality | Pandera contracts on silver; dbt tests on gold (uniqueness, relationships, ranges, no look-ahead leakage); data quality limits that hold a bad build back from publishing |
| Transform | dbt-core + dbt-duckdb |
| Serving | Neon Postgres |

**Seasons:** by default the pipeline ingests the **two most recent seasons that have data**, walking back from the current season. Seasons that haven't started return no rows and are skipped.

### Gold tables
- `player_season_profile`: per-game and pace-adjusted per-100-possession rates, advanced metrics, and an `is_qualified` small-sample flag (≥10 GP, ≥10 MPG).
- `player_season_percentiles`: within-season percentiles (0–100) among qualified players.
- `player_game_form`: rolling 10-game form features that use **only prior games**, so they are safe as ML features. Regular season, play-in and playoff games only.
- `player_shot_bins` / `player_shot_zones`: a 2 ft half-court shot grid and zone splits from every field-goal attempt (one `nba_api` call per team per season).
- `player_archetypes`: K-Means archetypes and 2D PCA coordinates per season, built in Python after dbt. Each cluster gets its own name (clusters are matched one-to-one to archetype profiles; one with no good match gets a plain label such as "Rotation Big"). "3-and-D Wing" is given only to a cluster above the league average in both three-point rate and steals, so a season can have none.
- `player_archetype_mix`: soft archetypes. A small PyTorch autoencoder per season gives each qualified player a weight on every archetype (summing to 1), e.g. 78% Offensive Engine, 19% Floor General. Archetype profiles start at the K-Means centers and keep their names. The blend explains about 73% of the feature variance against about 58% for the hard label.
- `player_true_impact`: each player's estimated effect on team margin per 48 minutes, adjusted for teammates and opponents. It is a rating, not a causal estimate. The main estimate is a network adjusted plus-minus: all players in a season are solved jointly from team-game margins and each player's own plus-minus, with shared floor time estimated from minutes. It uses a ridge penalty toward a box-score prior, with the penalty's strength chosen by cross-validation grouped by game (the prior is relearned inside each training fold, so it never sees the games being scored), and is split (roughly) into offense and defense. Two experimental per-player cross-checks are stored too: double ML that controls for each main teammate's availability individually, and propensity weighting on the same teammate-by-teammate availability. The opponent-strength control for each game comes from a network refitted without it. Both use pre-game expected minutes, which keeps garbage time out, and run only for rotation players. With about 80 games per player they are too noisy to interpret (typical 90% ranges of ±12 to ±14 points per 48, measured before that refit was added), so the web app does not show them.

### Builds
`pipeline evaluate` is the benchmark for the impact model. It fits each rating on earlier games, predicts later ones from pre-game expected minutes, and saves the result in `lake/evaluations/`. On 2025-26 (618 test games) the typical error is 14.8 points of margin for the current model, 15.2 for shrunken plus-minus, 15.5 for average team margin and 17.5 for home court alone. These figures predate a fix to how the ridge penalty is chosen and have not been rerun. Their test games were never used in fitting, so they are fair for the old version, but the current one may choose a different penalty and score differently. A new model should beat the current one here before replacing it: add it to `RATINGS` in `pipeline/evaluate.py`.

Each gold build gets one build ID and a manifest, `lake/builds/<build_id>.json`: the Iceberg snapshot and row count of every gold table, the silver snapshots they came from, and the MLflow run ID. The manifest is written last, so a build that fails midway leaves none. `publish` sends the latest complete build to Neon if it is not held (see below), reading exactly the snapshots it lists. A lake built before manifests existed needs one `python -m pipeline gold` before it can publish.

### Data quality limits
Silver rejects impossible rows outright. Every gold build is then checked, per season, for problems row checks cannot see. A build that breaks any limit is **held**: its manifest records the broken limits in `held_reason`, `publish` refuses it before connecting to the database, and the published data stays as it was.

| Limit | Why |
|---|---|
| Season totals, advanced stats, game logs and shots all have rows | The app and models need all four |
| Shots cover at least 98% of the field-goal attempts in the game logs | Shots are fetched team by team, and an empty answer is skipped without an error. One missing team is about 3.3% |
| Season-total minutes match the game logs within 5%, plus one full night of games on the high side | Two separate downloads that should agree; a shortfall means missing games or players |
| At most 1% of games lack exactly two teams in the game logs | The impact model drops such games without an error |
| At most 1% of team-games have under 235 player-minutes | A team plays 240 without overtime, so less means missing players |
| At most 1% of player-games have no plus-minus, 1% of players no advanced stats, and 1% of qualified players a missing model input or impact rating | These rows are otherwise dropped without an error |
| Teams average 80 to 140 points (from 20 team-games) | Season averages since 1996-97 run from about 92 to 116 |
| Players, games, player-games and shots are no more than 1% below the last good build, and no season has gone | A season only gains data |

None of them needs a minimum amount of data, so the first weeks of a season pass. Game checks leave out the last two days, when the downloads can disagree for normal reasons, and the 1% limits always allow a single case. The limits and their reasons are in `pipeline/quality.py`. They were set from the shape of the data and tested on invented seasons, not yet on a real build. The comparison with the last good build starts with the second build after this check was added.

`publish` prints the limit that was broken and the build ID. Usually the fix is to download again (`python -m pipeline run`): a build that passes replaces the held one. If the data is right after all, release that build by name, then publish:

```bash
python -m pipeline release --build <build_id> --reason "checked against nba.com"
python -m pipeline publish
```

A release covers that one build, which must be the latest. The broken limits, the reason and the time stay in its manifest, and the next build is checked afresh.

### Database schema
The Postgres schema is managed with [Alembic](https://alembic.sqlalchemy.org) migrations in `migrations/`. They add `player` and `team` tables and a `publish_log`, link every gold row to a player-season with foreign keys, check values such as percentiles (0-100), index the lookups the app makes, and create an `app` schema for data the application writes. Existing gold tables are converted in place.

```bash
export NBA_MIGRATION_DATABASE_URL=...   # the owner role; there is no fallback to the other URLs
alembic upgrade head
```

`publish` needs the migrated schema and stops with a message, changing nothing, if a migration is missing. It replaces all rows of every gold table in one transaction, so readers see the previous build until the new one is complete, and a failure on any table leaves everything as it was. Each publish adds a row to `gold.publish_log`: the build ID, time, row counts, Iceberg snapshot IDs and MLflow run ID.

After a publish, the pipeline clears the web app's page cache if `NBA_WEB_URL` (the site's address) and `NBA_REVALIDATE_SECRET` (any long random string, set to the same value for the web app) are set. Otherwise pages can show the previous build for hours.

The migration and publish tests need a local Postgres and are skipped without one; the `server` fixture in `tests/conftest.py` shows how to start it. CI runs them.

### Run it
```bash
python -m venv .venv && .venv/Scripts/pip install -r requirements-pipeline.txt   # Windows path; use .venv/bin on macOS/Linux
python -m pipeline run                  # ingest -> silver -> gold -> publish to Neon
python -m pipeline run --no-publish     # keep everything local
python -m pipeline run --season 2024-25 # specific season(s)
python -m pipeline gold                 # rebuild gold from existing silver (no API calls)
python -m pipeline evaluate --season 2025-26   # score the impact ratings on games they have not seen
python -m pipeline sample               # fill an empty local database with an invented season (used by Docker)
python -m pipeline publish              # republish the latest complete gold build to Neon
python -m pipeline release --build ID --reason "..."   # let a held build be published (see Data quality limits)
python -m pipeline pbp --season 2025-26 # play-by-play for finished games (about 1.5 h per season; resumable, --limit N for part)
python -m pytest                        # offline tests (synthetic data, no network)
uvx ruff@0.17.8 check .                 # lint (settings in ruff.toml; the legacy Streamlit files are excluded)
```
Data lives in `lake/` (git-ignored). Set `NBA_LAKE_ROOT` to move it.

### Experiment tracking (MLflow)

Every gold build is recorded in [MLflow](https://mlflow.org) (open source, runs locally, no account). The run is tagged with the build ID and the Iceberg snapshot id of each silver table it read, and it has a nested run per model and season:

- **Archetypes:** settings, silhouette score, inertia, PCA explained variance, cluster sizes, a silhouette sweep over 4-12 clusters (`sweep_silhouette`, step = k), the output table, and the fitted scaler + K-Means saved as a new version of the registered model `nba-archetypes`.
- **Soft archetypes:** settings, variance explained by the blend vs the hard label (`r2_soft`, `r2_hard`), how often the top archetype matches the hard label, average top weight, and how far the archetype profiles moved from the K-Means centers.
- **True impact:** settings, the cross-validated ridge lambda, home-court term, residual SD, share of identifiable players, median standard error, and how closely the double ML and propensity cross-checks agree with the network estimate.

Runs are stored in `lake/mlflow.db` with files in `lake/mlartifacts/` (both git-ignored). Set `MLFLOW_TRACKING_URI` to use another server, or `NBA_MLFLOW=0` to turn tracking off. Browse the runs with:

```
mlflow ui --backend-store-uri sqlite:///lake/mlflow.db
```

### Security
- Secrets come only from environment variables (`.env` is git-ignored). Connection strings are never logged.
- TLS is enforced for Postgres (`sslmode=require` is added if missing). Only a database on this machine, or in the same Compose network, can opt out, with `sslmode=disable`.
- Use least-privilege roles from [`sql/neon_roles.sql`](sql/neon_roles.sql): `nba_pipeline` writes rows in `gold` through `NEON_PIPELINE_DATABASE_URL`, and the app reads it with the read-only `nba_app` through `NEON_DATABASE_URL`. `nba_api` (for the planned API) reads `gold` and writes only to `app`. Only the owner can change tables.
- Seasons are strictly validated, and lake paths can't escape the lake root. Table names come from a fixed allowlist, and rows are loaded with `COPY`.
- Writes are atomic: bronze uses temp-file-then-rename, Iceberg commits a snapshot per write, and Neon gets the whole build in one transaction.
- Dependencies are pinned. CI runs the Python tests, ruff, and the web app's ESLint, type checks and unit tests with read-only permissions and no credentials.
