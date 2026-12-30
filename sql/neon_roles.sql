-- Least-privilege roles for the serving database. Run once as the owner, after `alembic upgrade head`.
-- Replace the passwords, then put each connection string in its own env var:
--   NBA_MIGRATION_DATABASE_URL -> the owner: the only role that can change tables. Set it only while migrating.
--   NEON_PIPELINE_DATABASE_URL -> nba_pipeline: replaces the rows in gold
--   NEON_DATABASE_URL          -> nba_app: the web app, reads gold
--   (the API, from phase 2)    -> nba_api: reads gold, writes only to app
CREATE ROLE nba_pipeline LOGIN PASSWORD 'CHANGE_ME_pipeline';
CREATE ROLE nba_app      LOGIN PASSWORD 'CHANGE_ME_app';
CREATE ROLE nba_api      LOGIN PASSWORD 'CHANGE_ME_api';

REVOKE ALL ON SCHEMA gold, app FROM PUBLIC;
GRANT USAGE ON SCHEMA gold TO nba_pipeline, nba_app, nba_api;
GRANT USAGE ON SCHEMA app TO nba_api;

GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA gold TO nba_pipeline;
GRANT SELECT ON ALL TABLES IN SCHEMA gold TO nba_app, nba_api;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA app TO nba_api;

-- The same for tables that later migrations create (run by this same owner).
ALTER DEFAULT PRIVILEGES IN SCHEMA gold GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO nba_pipeline;
ALTER DEFAULT PRIVILEGES IN SCHEMA gold GRANT SELECT ON TABLES TO nba_app, nba_api;
ALTER DEFAULT PRIVILEGES IN SCHEMA app GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO nba_api;
