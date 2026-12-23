#!/usr/bin/env bash
# Starts CitSciSort for the Ibercivis sign-in checks: the local stack signing
# in through a sign-in service already running on this machine, seeded, and
# the web app on 3020, the address the service's registration for CitSciSort
# accepts. Returns once both answer.
#
# The checks hand in CONFORMANCE_CA, which `docker-compose.ibercivis.yml`
# reads as IBERCIVIS_SIGN_IN_CA. It has to exist before the API starts.
set -euo pipefail
cd "$(dirname "$0")/.."

export IBERCIVIS_SIGN_IN_CA=${CONFORMANCE_CA:?name the folder holding bundle.crt, the certificate authority of the sign-in service}

# vite can start beside a server that is already on 3020, one on 127.0.0.1 and
# the other on ::1, so `--strictPort` does not catch every case.
if (: </dev/tcp/localhost/3020) 2>/dev/null; then
  echo "Port 3020 is already in use by another server. Stop that server and run this script again." >&2
  exit 1
fi

# A project of its own, emptied first: the sign-in leaves an account
# `seed_local` did not make, and the local stack's database is not touched.
compose() {
  docker compose -p citscisort-ibercivis-checks \
    -f docker-compose.local.yml -f docker-compose.ibercivis.yml "$@"
}

compose down -v
compose up -d --build --wait db redis mailpit api worker
compose exec -T api python manage.py migrate --no-input
compose exec -T api python manage.py seed_local

log=${RUNNER_TEMP:-/tmp}/citscisort-web.log
(
  cd react-code
  VITE_IBERCIVIS_ACCOUNT_ISSUER=https://broker.localtest.me:8443/realms/citsci \
  VITE_IBERCIVIS_ACCOUNT_CLIENT_ID=citscisort \
    exec nohup npx vite --port 3020 --strictPort >"$log" 2>&1
) &
web_pid=$!

for _ in $(seq 1 60); do
  if ! kill -0 "$web_pid" 2>/dev/null; then
    echo "The web app stopped before it answered on 3020." >&2
    cat "$log" >&2
    exit 1
  fi
  if curl -sf -o /dev/null http://localhost:3020/login &&
    curl -sf -o /dev/null http://localhost:8030/api/docs/; then
    exit 0
  fi
  sleep 1
done
echo "CitSciSort did not answer on 3020 and 8030 within a minute." >&2
cat "$log" >&2
exit 1
