#!/usr/bin/env bash
# Create the local development and test databases for Scout.
#
# Run as a PostgreSQL superuser (e.g. `sudo -u postgres bash scripts/dev_db_setup.sh`).
# Local only: never run against a hosted/production database.
#
# Why superuser: on a stock local PostgreSQL, CREATE EXTENSION postgis requires a
# superuser. On Render the database user may create it directly (architecture
# §9.5.1), so the migration uses CREATE EXTENSION IF NOT EXISTS and works in both.
set -euo pipefail

ROLE="${SCOUT_DEV_DB_ROLE:-scout}"
PASSWORD="${SCOUT_DEV_DB_PASSWORD:-scout_dev}"
DATABASES=("${SCOUT_DEV_DB_NAME:-scout_dev}" "${SCOUT_TEST_DB_NAME:-scout_test}")
EXTENSIONS=(postgis pg_trgm unaccent fuzzystrmatch btree_gist pgcrypto)

if ! psql -tAc "SELECT 1 FROM pg_roles WHERE rolname = '${ROLE}'" | grep -q 1; then
  psql -v ON_ERROR_STOP=1 -c "CREATE ROLE \"${ROLE}\" LOGIN PASSWORD '${PASSWORD}';"
  echo "created role ${ROLE}"
fi

for db in "${DATABASES[@]}"; do
  if ! psql -tAc "SELECT 1 FROM pg_database WHERE datname = '${db}'" | grep -q 1; then
    createdb -O "${ROLE}" "${db}"
    echo "created database ${db}"
  fi
  for ext in "${EXTENSIONS[@]}"; do
    psql -v ON_ERROR_STOP=1 -q -d "${db}" -c "CREATE EXTENSION IF NOT EXISTS \"${ext}\";"
  done
  echo "extensions ready in ${db}: ${EXTENSIONS[*]}"
done
