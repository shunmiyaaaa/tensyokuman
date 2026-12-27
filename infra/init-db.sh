#!/bin/sh
set -eu
psql -v ON_ERROR_STOP=1 --username postgres --dbname tensyokuman <<'SQL'
\getenv pass APP_DB_PASS
CREATE ROLE tensyokuman LOGIN PASSWORD :'pass' NOSUPERUSER NOBYPASSRLS;
GRANT CREATE, USAGE ON SCHEMA public TO tensyokuman;
SQL
