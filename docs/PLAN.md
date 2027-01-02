# Development plan

Delivery plan for the [platform upgrade PRD](PRD.md), checked against the code and data on 25 December 2026.
Each numbered item is one pull request. Requirement IDs (DB-1, P1, ...) refer to the PRD.

## Gaps found in the PRD

| Finding | What it changes |
|---|---|
| Recent form includes preseason, All-Star and NBA Cup final games | Early-season form is wrong. Filter it like True Impact: regular season, play-in and playoffs |
| 516 form rows, all preseason, have no matching player-season | The foreign keys in DB-2 fail until form is filtered |
| The web app uses Neon's own database driver, and both the web app and publish force TLS | Docker `core` can't use a plain local Postgres. Switch to the standard `pg` driver, with a local-only TLS opt-out |
| Each gold build writes eight separate Iceberg snapshots with no shared build ID | Create a build manifest first: publish logs, caching and drift checks need it |
| A held build could still go out through `pipeline publish` | Save the pass/fail result in the manifest and have publish enforce it |
| `TRUNCATE` would block readers during a publish | Replace rows with `DELETE` + `INSERT` in one transaction |

## Phase 1: Foundations

**Status, 31 December 2026:** all seven items are built, and the live Neon database is migrated and republished.

1. **Baseline:** commit `pbp.py` with tests and a CLI command. Add ruff, ESLint and type checks to CI.
2. **Form fix:** filter game types, and add a dbt test that every form row has a player-season.
3. **Build manifest:** record the build ID, snapshot IDs, MLflow run ID and row counts.
4. **Schema:** Alembic, `player` and `team` tables, keys, checks, indexes, the `app` schema and database roles.
   This is the riskiest item because it changes the live Neon schema: rehearse it on a Neon branch or local Postgres first.
5. **Publish (P1, P2):** one transaction and `publish_log`, tested by forcing the last table to fail. Load with `COPY`
   (today's multi-row inserts are very slow) and write only the columns the schema has. Migrate Neon after this lands,
   because the current publish can't write to the migrated tables.
6. **Web fixes (P3, P4):** show missing percentiles as missing, and clear the cache after a publish.
7. **Docker `core`:** the `pg` driver, sample data, and pipeline and web images. The API joins in phase 2.
   Host ports must be configurable; 3000-3002, 3004, 5432 and 5433 are already used on the development machine.

## Built early

On 31 December 2026 four features were built in the web app, reading `gold` directly, ahead of their phases:

| Feature | Planned in | What the phase still adds |
|---|---|---|
| Recent form chart | 2 | The API endpoint |
| Similar players | 2 | The API endpoint. Move the calculation there so the agent can use it |
| Metrics explorer | 5 | Cube, player-game and shot-zone metrics, and the agent tool. `web/src/lib/metrics.ts` holds the definitions to move |
| New comparison report (P5, AG-6) | 3 | The shared agent tools and tracing. It already checks that each number exists in the data, but not that it is used correctly |

## Later phases

| Phase | Pull request order | Finished when |
|---|---|---|
| 2. API | FastAPI base and errors, player endpoints, form and similar players, generated types, web pages | Low-minutes players return `null`; profiles respond within 200 ms |
| 3. Ask Scout | Evaluation questions, tools, agent and number checker, Langfuse, streaming page with limits and feedback, new comparison report | PRD section 7 targets are met |
| 4. What-if and monitoring | Save the full model, BentoML, What-if page, Prometheus and Grafana, drift checks and publish hold | Unchanged inputs reproduce the published mix; altered data is held |
| 5. Explorer | Cube model with SQL checks, explore endpoint, page, agent tool | Every measure matches hand-written SQL |
| 6. Lineups | Rotation download, DuckDB stints, Spark stints, lineup impact, held-out comparison, SeaweedFS | Stints match scores and minutes; switch only if predictions improve |

- **Phase 3:** write the evaluation questions first so they aren't shaped by the agent. With only 30 questions the
  85% and 90% targets are rough, so aim for 60 or more.
- **Phase 4:** the publish hold is built for data quality (`pipeline/quality.py`). Limits on the models (MO-6) still
  need the values of several real builds.
- **Phase 4:** MLflow stores model files under local Windows paths, which containers can't read. Fix that before BentoML.
- **Phase 6:** the held-out comparison already exists (`python -m pipeline evaluate`); add the lineup model to it. Build the DuckDB version before Spark, so there is a trusted answer to compare against. SeaweedFS goes
  last because nothing else needs it.

## Order

Phase 1, 2, 3, then 4, 5. Phase 6 can run alongside any of them after phase 1. The play-by-play download can start as
soon as item 1 lands: 30 of about 1,320 games for 2025-26 are stored, and the rest takes about 1.5 hours.

## Assumptions

The PRD's suggested answers to its open decisions: Ask Scout stays local, Streamlit retires after phase 2, and lineups
start with one season.
