-- Least-privilege roles for the gold serving layer. Run once in the Neon SQL editor as the owner.
-- Replace the passwords, then put each connection string in its own env var:
--   NEON_PIPELINE_DATABASE_URL -> nba_pipeline (writes gold)   NEON_DATABASE_URL -> nba_app (read-only)
CREATE ROLE nba_pipeline LOGIN PASSWORD 'CHANGE_ME_pipeline';
CREATE ROLE nba_app      LOGIN PASSWORD 'CHANGE_ME_app';

CREATE SCHEMA IF NOT EXISTS gold AUTHORIZATION nba_pipeline;
REVOKE ALL ON SCHEMA gold FROM PUBLIC;

GRANT USAGE ON SCHEMA gold TO nba_app;
-- Tables are recreated on each publish, so grant on future tables created by the pipeline role.
ALTER DEFAULT PRIVILEGES FOR ROLE nba_pipeline IN SCHEMA gold GRANT SELECT ON TABLES TO nba_app;
GRANT SELECT ON ALL TABLES IN SCHEMA gold TO nba_app;
