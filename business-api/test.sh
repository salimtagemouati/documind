#!/bin/sh
# Runs every business API test with only Docker installed:
#   business-api/test.sh            unit and integration tests, then the production image
#   business-api/test.sh --no-image unit and integration tests only
# TEST_ARGS is passed to the xUnit runner, for example TEST_ARGS="--filter-class *ProxyTests".
# Nothing is mounted from the repository and nothing is published on the host. Everything created
# here is removed at the end, except the named volume that caches NuGet packages.
set -eu

here=$(cd "$(dirname "$0")" && pwd)
root=$(dirname "$here")
sdk=mcr.microsoft.com/dotnet/sdk:10.0.405-noble
run=documind-business-test-$$-$(od -An -N4 -tx1 /dev/urandom | tr -d ' \n')
owner_password=$(od -An -N16 -tx1 /dev/urandom | tr -d ' \n')
api_password=$(od -An -N16 -tx1 /dev/urandom | tr -d ' \n')

cleanup() {
    docker rm -f "$run-tests" "$run-db" "$run-api" >/dev/null 2>&1 || true
    docker network rm "$run" >/dev/null 2>&1 || true
    docker image rm "$run" >/dev/null 2>&1 || true
}
trap cleanup EXIT
trap 'exit 130' INT TERM

docker network create "$run" >/dev/null
docker run -d --name "$run-db" --network "$run" --tmpfs /var/lib/postgresql/data \
    -e POSTGRES_USER=documind_owner -e POSTGRES_DB=documind -e POSTGRES_PASSWORD="$owner_password" \
    pgvector/pgvector:pg16 >/dev/null

# Over TCP, because the image's setup phase answers on the socket and then restarts.
tries=0
until docker exec "$run-db" pg_isready -q -h 127.0.0.1 -U documind_owner -d documind; do
    tries=$((tries + 1))
    [ "$tries" -lt 60 ] || { echo "PostgreSQL did not start" >&2; exit 1; }
    sleep 0.5
done

for name in $(cd "$root" && ls backend/migrations/*.sql scripts/001_init_schema.sql | awk -F/ '{print $NF " " $0}' | sort | cut -d' ' -f2); do
    docker exec -i "$run-db" psql -q -v ON_ERROR_STOP=1 --single-transaction -U documind_owner -d documind \
        <"$root/$name" >/dev/null 2>"${TMPDIR:-/tmp}/$run.log" || { cat "${TMPDIR:-/tmp}/$run.log" >&2; rm -f "${TMPDIR:-/tmp}/$run.log"; echo "$name failed" >&2; exit 1; }
    rm -f "${TMPDIR:-/tmp}/$run.log"
done
echo "ALTER ROLE documind_api PASSWORD '$api_password'" | docker exec -i "$run-db" psql -q -U documind_owner -d documind

connection="Host=$run-db;Database=documind"
COPYFILE_DISABLE=1 tar --no-xattrs -C "$here" --exclude=bin --exclude=obj --exclude=TestResults -cf - . |
    docker run --rm -i --name "$run-tests" --network "$run" -v documind-business-api-nuget:/root/.nuget/packages \
        -e DOTNET_CLI_TELEMETRY_OPTOUT=1 -e DOTNET_NOLOGO=1 \
        -e TEST_ADMIN_DATABASE="$connection;Username=documind_owner;Password=$owner_password" \
        -e TEST_API_DATABASE="$connection;Username=documind_api;Password=$api_password" \
        "$sdk" sh -ec '
            mkdir /work && cd /work && tar xf -
            dotnet restore tests/DocuMind.BusinessApi.Tests --locked-mode --verbosity quiet
            exec dotnet run --project tests/DocuMind.BusinessApi.Tests --no-restore -- "$@"' tests ${TEST_ARGS:-}

[ "${1:-}" != --no-image ] || exit 0

echo "Checking the production image"
docker build -q -t "$run" "$here" >/dev/null
key() { od -An -N32 -tx1 /dev/urandom | tr -d ' \n'; }
docker run -d --name "$run-api" "$run" >/dev/null
tries=0
while [ "$(docker inspect -f '{{.State.Running}}' "$run-api")" = true ]; do
    tries=$((tries + 1))
    [ "$tries" -lt 40 ] || { echo "The image keeps running without its secrets" >&2; exit 1; }
    sleep 0.5
done
[ "$(docker inspect -f '{{.State.ExitCode}}' "$run-api")" = 1 ] || { echo "Unexpected exit code" >&2; exit 1; }
docker logs "$run-api" 2>&1 | grep -q "JWT_PUBLIC_KEY must be" || { echo "Unexpected startup error" >&2; exit 1; }
docker rm "$run-api" >/dev/null
public_key=$(openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:P-256 -pkeyopt ec_param_enc:named_curve |
    openssl pkey -pubout | grep -v -- ----- | tr -d '\n')
docker run -d --name "$run-api" --network "$run" --read-only --cap-drop ALL --security-opt no-new-privileges:true \
    -e JWT_PUBLIC_KEY="$public_key" -e INTERNAL_SERVICE_KEY="$(key)" -e AI_SERVICE_URL=http://127.0.0.1:8080 \
    -e BUSINESS_DATABASE_URL="$connection;Username=documind_api;Password=$api_password" "$run" >/dev/null
tries=0
until [ "$(docker inspect -f '{{.State.Health.Status}}' "$run-api")" = healthy ]; do
    tries=$((tries + 1))
    [ "$tries" -lt 60 ] || { docker logs "$run-api" >&2; echo "The image did not become healthy" >&2; exit 1; }
    sleep 0.5
done
user=$(docker inspect -f '{{.Config.User}}' "$run-api")
case "$user" in "" | 0 | root) echo "The image runs as root" >&2; exit 1 ;; esac
docker logs "$run-api" 2>&1 | grep -v '^{' && { echo "The log is not JSON lines" >&2; exit 1; }
echo "Image is healthy: user $user, read-only file system, no capabilities, refuses to start without secrets"
