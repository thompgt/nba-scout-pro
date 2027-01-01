# NBA Scout Pro: platform upgrade PRD

| | |
|---|---|
| Status | Draft for review |
| Date | 25 December 2026 |
| Scope | Postgres improvements, SeaweedFS, Cube, API, Docker, monitoring (system and ML), BentoML, LangGraph, Langfuse, PySpark |
| Budget | $0: every component runs on a free licence or free tier (section 3) |

## 1. Summary

NBA Scout Pro compares two players well, but it can only answer the questions its pages were built for. This upgrade adds four things a user can see:

1. **Ask Scout:** ask a question in plain English and get an answer whose numbers have been checked against the data.
2. **What-if:** change a player's usage, passing or rebounding and see how their archetype mix shifts.
3. **Explorer:** rank and filter players by any supported metric, team, season or archetype.
4. **Better True Impact:** use the lineups that were really on court instead of estimating them from minutes.

The rest of the work (database, API, storage, Docker, monitoring) makes those features reliable and repeatable.

## 2. Where the app is today

```
nba_api -> Parquet (bronze) -> Iceberg (silver) -> DuckDB + dbt + Python models (gold) -> Neon Postgres -> Next.js
                                                                 \-> MLflow (local)
```

- The silver tables hold about 340,000 rows: 295,095 shots, 42,384 player-games and 1,083 player-seasons in each of two season tables. The local lake is 54 MB.
- Eight gold tables, about 156,000 rows in total, are published to Neon.
- The only AI feature is a two-paragraph Gemini comparison of two players.

### Problems to fix

| # | Problem | Where | Effect |
|---|---|---|---|
| P1 | Each gold table is swapped in its own transaction | `pipeline/publish.py` | A failure midway leaves new and old tables mixed |
| P2 | Tables are dropped and recreated with only a primary key: no foreign keys, migrations or season/player indexes | `pipeline/publish.py` | Broken links between tables go unnoticed and the schema has no history |
| P3 | Missing percentiles become `0` in the AI prompt | `web/src/lib/report.ts` | An API request for a low-minutes player tells the model they rank "0th" |
| P4 | Nothing clears the web cache after a publish | `web/src/lib/data.ts` | Pages can be out of date for hours |
| P5 | The AI report ignores True Impact, archetype mix, shot zones and recent form | `web/src/lib/report.ts` | Reports miss the most distinctive data |
| P6 | True Impact estimates shared court time from box-score minutes | `pipeline/impact.py` | Teammates who often play together are hard to separate |
| P7 | The pipeline is run by hand, with no failure or freshness signal | `pipeline/cli.py` | Stale data is found by accident |
| P8 | No containers, and CI does not lint Python or check the web app | repo root, `.github/workflows/` | Setup is manual and web errors can be merged |

## 3. Is it free?

Yes, for this personal, non-commercial project. Licences were read from each project's repository or package record on 25 December 2026, and plan limits from the vendors' own pages.

| Component | Licence or plan | Cost | Limit to know about |
|---|---|---|---|
| PostgreSQL | PostgreSQL Licence | Free | None |
| Neon | Free plan | Free, no card | 1 GB storage, 100 compute-hours and 5 GB outbound data per project |
| Alembic, FastAPI, LangGraph | MIT | Free | None |
| SeaweedFS | Apache 2.0 | Free | None |
| Cube Core | Apache 2.0, some parts MIT | Free, self-hosted | Cube Cloud is a separate paid product and is not used |
| BentoML | Apache 2.0 | Free, self-hosted | BentoCloud is a separate hosted product and is not used |
| PySpark | Apache 2.0 | Free | None |
| Prometheus, Evidently | Apache 2.0 | Free | None |
| Grafana | AGPL 3.0 | Free | If you modify it and offer it to others over a network, you must share those changes |
| Langfuse Cloud | Hobby plan | Free, no card | 50,000 units a month, 30 days of data access, 2 users |
| Docker Desktop | Docker subscription terms | Free for personal, educational and small-business use | Companies with 250+ employees or $10M+ revenue must pay |
| Gemini API | Free tier, Flash and Flash-Lite | Free | Google uses free-tier content to improve its products; the request limits for your account are shown in AI Studio |

**Rules that keep it free**
- Add no billing details to Neon, Langfuse or Google AI Studio. A used-up quota then stops the feature and never creates a bill.
- Use Langfuse Cloud, not self-hosting. Self-hosting is free too, but needs Postgres, ClickHouse, Redis and object storage running all the time.
- Everything else runs locally in Docker. Public hosting for the new services is out of scope, because free hosting has not been assessed.

## 4. Target architecture

```
nba_api --> bronze Parquet --> silver Iceberg --> DuckDB + dbt --> gold Iceberg --> Neon Postgres
                |                    ^                 |                               |
                \-- PySpark ---------/                 \--> models --> MLflow          |
                    lineup stints                                        |             |
                                                                         v             v
   [ files above live in SeaweedFS ]                                  BentoML       Cube Core
                                                                      what-if       metrics
                                                                         \             /
   Next.js  <------------------------  FastAPI  <-------------------------\-----------/
                                          |
                                          \--> LangGraph agent --> Gemini
                                                    \--> Langfuse (traces, scores)

   Prometheus + Grafana: service and pipeline health       Evidently: data and model drift
```

**Main decisions**
- DuckDB stays the main engine. PySpark is used for one job, included for learning.
- FastAPI is the only entry point for new features. Existing pages keep their direct, cached Neon reads until they are moved one at a time.
- If the API is not configured, the web app hides the new tabs and everything that works today still works.
- LangGraph runs inside the FastAPI service. BentoML is separate because it needs PyTorch.

## 5. Requirements by component

### 5.1 Relational database

**What improves:** every page shows data from the same build, and players, teams and seasons always link up.

- **DB-1** Manage the schema with Alembic migrations. The pipeline stops creating and dropping live tables.
- **DB-2** Add `player` and `team` tables. Link each player-season to a player, and link the other gold tables to their player-season with foreign keys.
- **DB-3** Index the lookups the app makes, mainly `(season, player_id)`. Add check constraints such as percentiles between 0 and 100. Confirm each index is used with `EXPLAIN`, and drop any that is not.
- **DB-4** Load staging tables first, then replace all gold rows in **one** transaction. Readers see the old build until the new one commits.
- **DB-5** Record every publish in `publish_log`: build ID, time, row counts, Iceberg snapshot IDs and MLflow run ID.
- **DB-6** Put app data (saved reports, agent answers, feedback) in a separate `app` schema, using JSONB for flexible fields. No NoSQL database is needed.
- **DB-7** Keep least-privilege roles: the pipeline writes `gold`, the web app only reads it, and the API reads `gold` and writes only to `app`.

**Done when:** a publish forced to fail on the last table leaves all eight tables on the previous build, and migrations build an empty database from scratch.

### 5.2 SeaweedFS (object storage)

**What improves:** containers share one copy of the data and model files, using the same S3 interface as cloud storage. Users will not notice this directly.

It replaces MinIO, whose community repository was archived in April 2026.

- **OS-1** Use separate buckets for bronze, the Iceberg warehouse and MLflow files.
- **OS-2** Add a small storage layer. `bronze.py` and `config.py` currently assume local paths; `catalog.py` already isolates the Iceberg catalog.
- **OS-3** Move the Iceberg catalog from SQLite to the local Postgres so several containers can use it.
- **OS-4** Keep local disk as the default for tests and quick runs, chosen by environment variable.
- **OS-5** Copy the existing `lake/` and compare row counts. Never delete the original automatically.

**Done when:** the full pipeline gives the same gold row counts on local disk and on SeaweedFS.

### 5.3 API design (FastAPI)

**What improves:** the web app, the agent and any future client use the same data rules, and the web app's types are generated from the API instead of written by hand.

| Endpoint | Purpose |
|---|---|
| `GET /v1/seasons` | Seasons available |
| `GET /v1/players?season=&team=&q=&cursor=` | Search players, in pages |
| `GET /v1/players/{id}/seasons/{season}` | Profile, percentiles, archetype mix and impact |
| `GET /v1/players/{id}/seasons/{season}/shots` | Shot bins and zones |
| `GET /v1/players/{id}/seasons/{season}/form` | Rolling 10-game form (published today but unused) |
| `GET /v1/players/{id}/seasons/{season}/similar` | Closest players by style |
| `POST /v1/explore` | Explorer queries, from an allowlist of metrics |
| `POST /v1/what-if` | Archetype what-if, through BentoML |
| `POST /v1/ask` | Ask Scout, streamed |
| `POST /v1/answers/{id}/feedback` | Thumbs up or down |
| `GET /health/live`, `GET /health/ready`, `GET /metrics` | Operations |

- **API-1** Validate all input. Return errors in one standard format (RFC 9457) and never expose internal details.
- **API-2** Return the build ID with every data response, and use it for caching (`ETag`).
- **API-3** Return missing values as `null`, never `0`. This also fixes P3.
- **API-4** Rate-limit the AI endpoints and cap their daily use. Keep the API private to the web server, which calls it with a service token.
- **API-5** After a publish, the pipeline calls a protected web endpoint that clears the `gold` cache. This fixes P4.

**Done when:** the OpenAPI document generates the web app's types, and a low-minutes player returns `null` percentiles.

### 5.4 Docker

**What improves:** a new machine goes from clone to running app with one command.

- **DK-1** One image each for the pipeline, API, BentoML service and web app: pinned versions, non-root user, health checks. PyTorch is CPU-only.
- **DK-2** Use Compose profiles so only what is needed runs:

| Profile | Starts |
|---|---|
| `core` | Local Postgres, API, web |
| `lake` | SeaweedFS, pipeline |
| `ml` | BentoML, MLflow |
| `explore` | Cube |
| `spark` | PySpark job, which exits when finished |
| `monitoring` | Prometheus, Grafana |

- **DK-3** Make every host port configurable, with defaults that avoid the trading platform's containers.
- **DK-4** Set memory limits. Docker on the development machine has about 16 GB, shared with other projects.
- **DK-5** Pass secrets through environment variables and never copy them into an image.

**Done when:** `docker compose --profile core up` serves the comparison page from sample data with no cloud account.

### 5.5 Monitoring

**What improves:** you learn that data is stale, or a model has shifted, before a user does.

**System (Prometheus and Grafana)**
- **MO-1** Track request rate, errors and response time for the API and BentoML.
- **MO-2** Track the age of the last successful publish, duration of each pipeline stage and rows per table. The pipeline is a short-lived job, so the API exposes these from `publish_log`.
- **MO-3** Alert on: no publish for 48 hours in season, a table shrinking by over 20%, an API error rate over 5%.

**Machine learning (Evidently and MLflow)**
- **MO-4** On each build, compare model inputs with the previous build and save the Evidently report to MLflow.
- **MO-5** Track archetype silhouette score, share of players whose archetype changed, and True Impact's agreement with its two cross-checks.
- **MO-6** If a model breaks its agreed limits, hold the publish and keep the previous build live. Set the limits from several real builds, not by guesswork.

**Done when:** a deliberately altered input is flagged and is not published.

### 5.6 BentoML (model serving)

**What improves:** archetypes become interactive. Today they are fixed labels calculated in the pipeline.

*Example: "What does this player look like if their usage rises from 22% to 30%?" The page shows the mix moving from Floor General towards Offensive Engine.*

- **ML-1** Save the whole soft-archetype model in MLflow: scaler, encoder, archetype profiles and names. Today only the scaler and K-Means are registered; the PyTorch encoder is discarded.
- **ML-2** Import the approved version for each season into BentoML and return its version with every result.
- **ML-3** Accept the nine existing inputs: scoring, true shooting, assist, usage, offensive and defensive rebounding, steals, blocks and three-point rate. Limit each to the range seen that season.
- **ML-4** Describe the result as a change in **style**, not a performance forecast. Raising usage in real life would change other stats too.

**Done when:** unchanged inputs reproduce the published mix within rounding, and 95% of local requests finish within 200 ms.

### 5.7 Cube (metrics layer)

**What improves:** the Explorer can slice metrics many ways without a new SQL query for each view, and each metric has one definition shared by the Explorer and the agent.

*Example: "Average True Impact by archetype and team, qualified players only."*

- **CU-1** Model player-seasons, player-games and shot zones over the `gold` schema.
- **CU-2** Dimensions: season, team, archetype, qualified, shot zone, game month. Measures: players, games, points per 100 possessions, shooting percentage, average impact.
- **CU-3** Calculate rates from totals (made shots / attempts), never by averaging percentages.
- **CU-4** Only the API may call Cube. Cube uses a read-only database role.

**Done when:** each measure matches a hand-written SQL query in a test, and the Explorer supports ranking, filtering and one breakdown.

### 5.8 LangGraph (Ask Scout agent)

**What improves:** users can ask questions no page was built for.

*Examples: "Find three players with a similar style who take more threes." "Why does True Impact rate this player below his plus-minus?"*

```
understand question -> choose tools -> fetch data -> draft answer -> check numbers -> answer
                            ^                                             |
                            \------------- fix, at most twice ------------/
```

- **AG-1** Give the agent only fixed, read-only tools: find player, get profile, compare, similar players, explore metrics, what-if. It cannot write SQL.
- **AG-2** Check every number in the draft against the fetched data in ordinary code, not with another model. If it still fails after two fixes, show the data without the unsupported text.
- **AG-3** Show the source table, season and build ID with each answer.
- **AG-4** Say plainly when data is missing. Salaries, injuries and contracts are not in the dataset, so "cheaper" cannot be answered.
- **AG-5** Limit each question to 8 model calls and 30 seconds. Treat the user's text as untrusted.
- **AG-6** Rebuild the comparison report on the same tools so it includes impact, mix, shot zones and form. This fixes P5.
- **AG-7** Keep the model name in configuration, with a fallback model as today.

**Done when:** it meets the evaluation targets in section 7.

### 5.9 Langfuse (AI tracing and evaluation)

**What improves:** when an answer is poor, you can see which step failed and prove that a prompt change helped.

- **LF-1** Trace each question: steps, tools, model, tokens, time and result of the number check.
- **LF-2** Attach user feedback to the trace.
- **LF-3** Keep an evaluation set of at least 30 questions covering lookups, comparisons, similar players, unanswerable questions and prompt-injection attempts.
- **LF-4** Send no IP addresses, emails or keys. Tell users not to enter personal information, since both Langfuse and Gemini's free tier receive the question.
- **LF-5** The agent must keep working if Langfuse is unavailable or its quota is used up.

**Done when:** two prompt versions can be compared on the same evaluation set.

### 5.10 PySpark (learning goal)

**Honest scope:** this project does not need Spark. At roughly 520 play-by-play events per game, a season of about 1,300 games is under 700,000 rows, which DuckDB handles easily. Spark is here to learn distributed processing on a job that also improves the app.

**What improves:** True Impact currently guesses how long teammates shared the court. PySpark will build **lineup stints**: each stretch when the same ten players were on court, with points scored and possessions.

- **SP-1** Finish and commit `pipeline/pbp.py`, the existing resumable play-by-play download. 30 games are stored so far.
- **SP-2** Also download the NBA rotation data (`GameRotation`), which gives player IDs with times on and off court. Play-by-play alone is not enough: substitutions name the incoming player only by surname, and starters of later periods are not listed.
- **SP-3** Build stints with PySpark using window functions, joins, partitioning and Spark SQL. Read Parquet and write Parquet.
- **SP-4** Load the result through the existing Pandera checks and Iceberg writer, so Spark is not tied into the rest of the pipeline.
- **SP-5** Write the same job in DuckDB as a check, and publish an honest speed comparison.
- **SP-6** Fit a lineup-based True Impact beside the current one. Switch only if it predicts held-out games better.
- **SP-7** Run in the official Spark container, pinned to 4.1, to avoid Windows and Java setup. The newest Spark is 4.3, but Iceberg 1.12 has no package for it, and staying on 4.1 keeps direct Iceberg writes possible later.

**Done when:** each checked game has ten players on court in every stint, stint points add up to the final score, player minutes match the box score within one minute, and Spark and DuckDB agree.

**Time to plan for:** the play-by-play download takes about 1.5 hours per season because of polite rate limiting, and rotation data needs a similar extra run. Both can stop and resume.

## 6. Delivery plan

Each phase is useful by itself and ends with working software.

| Phase | Includes | Result | Depends on |
|---|---|---|---|
| 1. Foundations | Postgres, Docker `core`, CI lint and unit tests, fixes P1 to P4 | Consistent data, one-command start | None |
| 2. API | FastAPI, generated types, form and similar-player endpoints | Recent form and similar players in the web app | 1 |
| 3. Ask Scout | LangGraph, Langfuse, evaluation set, new comparison report | Question answering with checked numbers | 2 |
| 4. What-if and monitoring | BentoML, Evidently, Prometheus, Grafana | Interactive archetypes, stale-data and drift alerts | 2 |
| 5. Explorer | Cube, Explorer page, agent metrics tool | Slice and rank any supported metric | 2, 3 |
| 6. Lineups | SeaweedFS, PySpark stints, lineup-based impact | Better True Impact | 1 |

- Phases 3 and 4 can run in parallel, and phase 6 can start any time after phase 1.
- The long downloads for phase 6 can start early.
- **If only part is built, do phases 1 to 3.**
- CI stays at lint and unit tests: ruff and pytest for Python, ESLint for the web app. Tests needing containers or a model run locally.

## 7. How success is measured

| Measure | Today | Target |
|---|---|---|
| Tables from the same build after a failed publish | Not guaranteed | Always |
| Time for the web app to show a new publish | Up to hours | Under 1 minute |
| Numbers in Ask Scout answers that match the data | No agent today | 100% on the evaluation set |
| Evaluation questions answered correctly | No agent today | At least 85% |
| Unanswerable questions correctly declined | No agent today | At least 90% |
| Ask Scout response time, 95% of questions | No agent today | Under 20 seconds |
| API profile response, 95% of requests, local, database awake | No API today | Under 200 ms |
| True Impact error on held-out games | Measure in phase 6 | Lower than the current model, or do not switch |
| Monthly cost | $0 | $0 |

These targets are starting points. Confirm them after the first real measurements.

## 8. Risks

| Risk | Response |
|---|---|
| Too many services for one person to maintain | Phases, Compose profiles, and optional parts that can be off without breaking the app |
| Free AI quota runs out | Cache answers, cap daily use, show a clear message |
| A vendor changes its free plan | Langfuse is optional, the model name is configurable, and Postgres can run locally |
| The NBA site blocks or changes its API | Keep raw files, resume downloads, check columns. Run ingestion from a home connection, since cloud servers may be blocked |
| NBA data terms | Stay non-commercial, never commit raw data, and review the site's terms before any wider launch |
| Lineup data does not add up | Check it against scores and box-score minutes; exclude and count failed games |
| What-if results read as predictions | Label them as style changes and limit input ranges |
| Memory pressure on the development machine | Memory limits, and Spark runs only when needed |

## 9. Not included

- Kafka, Airbyte, Kubernetes, NoSQL, LlamaIndex, LangSmith, Delta Lake and Atoti: each is unnecessary here or duplicates something above.
- User accounts, betting features, live in-game data and salary data.
- Public hosting of the new services.

## 10. Decisions needed

1. **Public access:** should Ask Scout stay local, or be public later? Public use needs a hosting choice and stricter limits. *Suggested: local first.*
2. **Old Streamlit app:** retire `app.py` and its helper scripts once the web app covers them? *Suggested: yes, after phase 2.*
3. **Seasons:** how many seasons of lineup data? *Suggested: one first, then the second once the checks pass.*

## Appendix: compatibility checks

Checked on 25 December 2026 by resolving dependencies for Python 3.13 on Linux. This shows the versions can be installed together; nothing has been built or run yet.

| Environment | Resolved with |
|---|---|
| Pipeline | Current pins, plus Alembic 1.20.1, Evidently 0.7.23, s3fs 2026.9.0 |
| API and agent | FastAPI 0.168.4, LangGraph 1.3.6, Langfuse 5.3.0, SQLAlchemy 2.1.10 |
| Model serving | BentoML 1.4.40, MLflow 3.19.0, PyTorch 2.16.0, scikit-learn 1.10.0 |
| Spark | PySpark 4.1.4 (Iceberg 1.12.0 has a Spark 4.1 package) |

**Sources:** [Neon pricing](https://neon.com/pricing) · [Langfuse pricing](https://langfuse.com/pricing) · [Langfuse licence](https://langfuse.com/docs/open-source) · [Gemini pricing](https://aistudio.google.com/docs/pricing) · [Docker Desktop licence](https://docs.docker.com/subscription/desktop-license/) · [Cube architecture](https://docs.cube.dev/cube-core/architecture.md) · [Cube licence](https://github.com/cube-js/cube/blob/master/LICENSE) · [SeaweedFS](https://github.com/seaweedfs/seaweedfs) · [MinIO](https://github.com/minio/minio) · [BentoML](https://github.com/bentoml/BentoML) · [Iceberg releases](https://iceberg.apache.org/releases/)
