#!/bin/sh
# Migration 009 creates the login roles without passwords; this sets them on every start.
set -eu
psql -q -v ON_ERROR_STOP=1 -v ai="$AI_PASSWORD" -v sys="$SYSTEM_PASSWORD" -v api="$API_PASSWORD" <<'SQL'
SET log_statement = 'none';
ALTER ROLE documind_ai LOGIN PASSWORD :'ai';
ALTER ROLE documind_system LOGIN PASSWORD :'sys';
ALTER ROLE documind_api LOGIN PASSWORD :'api';
SQL
