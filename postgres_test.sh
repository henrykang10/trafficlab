#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
test -s output/hourly.csv || python3 traffic.py
export LAB_PASSWORD="$(python3 -c 'import secrets;print(secrets.token_hex(20))')"
# Each invocation owns its own private, temporary Compose project.
export COMPOSE_PROJECT_NAME="trafficlab_$$"
trap 'docker compose down -v' EXIT
docker compose up -d --wait db
run(){ docker compose exec -T db "$@"; }
run createdb -U postgres lab
run psql -X -v ON_ERROR_STOP=1 -U postgres -d lab < postgis.sql > output/postgres_plans.txt
run pg_dump -U postgres -Fc lab > output/lab.dump
run createdb -U postgres restored
run pg_restore -U postgres -d restored --exit-on-error < output/lab.dump
for name in lab restored; do
  run psql -X -v ON_ERROR_STOP=1 -U postgres -d "$name" -c 'COPY (SELECT * FROM hourly ORDER BY road,hour_utc) TO STDOUT WITH CSV HEADER' > "output/$name.csv"
  diff -u output/hourly.csv "output/$name.csv"
  run psql -X -v ON_ERROR_STOP=1 -U postgres -d "$name" -c 'COPY (SELECT * FROM readings ORDER BY event_id) TO STDOUT WITH CSV' > "output/$name.rows"
done
cmp output/lab.rows output/restored.rows
echo "PASS: PostGIS spatial join, repeat ingest, 144 aggregates and restored readings"
