#!/usr/bin/env bash
# Run the whole app locally with one command:  ./dev.sh
# First run sets everything up (Python venv, packages, demo data). Ctrl+C stops both servers.
#   ./dev.sh --reset   wipe the local database and reload the demo data
set -euo pipefail
cd "$(dirname "$0")"
ROOT=$(pwd)

say() { printf '\033[1m==> %s\033[0m\n' "$*"; }
die() { printf '\033[31m%s\033[0m\n' "$*" >&2; exit 1; }

command -v python3 >/dev/null || die "Python 3.12+ is needed: https://www.python.org/downloads/"
command -v npm >/dev/null || die "Node 20+ is needed: https://nodejs.org/"
python3 -c 'import sys; sys.exit(sys.version_info < (3, 12))' || die "Python 3.12+ is needed (found $(python3 --version))."

# --- backend setup (only does work when something changed) ---
cd "$ROOT/backend"
if [ ! -x .venv/bin/python ]; then
  say "Creating Python environment"
  python3 -m venv .venv
fi
if [ ! -f .venv/.installed ] || [ requirements.txt -nt .venv/.installed ]; then
  say "Installing backend packages"
  .venv/bin/pip install -q -r requirements.txt
  touch .venv/.installed
fi
if [ "${1:-}" = "--reset" ]; then
  say "Resetting local database"
  .venv/bin/python -m app.seed --reset
elif [ ! -f license_hub.db ]; then
  say "Loading demo data"
  .venv/bin/python -m app.seed
fi
if [ -f .env ]; then
  SIGNIN="sign in with your TA'AL editor username and password"
else
  # No TA'AL connection configured: offline demo with sample data and the seeded hub accounts.
  export TAAL_MODE=sample AUTH_MODE=local
  say "No backend/.env: OFFLINE DEMO with sample data. Copy backend/.env.example to backend/.env for live TA'AL."
  SIGNIN="offline demo sign-in: admin@taal.example / DemoPass2026!"
fi

# --- frontend setup ---
cd "$ROOT/frontend"
if [ ! -d node_modules ] || [ package-lock.json -nt node_modules/.package-lock.json ]; then
  say "Installing frontend packages"
  npm install --silent
fi

# --- run both; stop both on Ctrl+C or if either one exits ---
BACKEND=; FRONTEND=
cleanup() {
  trap - EXIT INT TERM
  echo; say "Stopping"
  for pid in $BACKEND $FRONTEND; do pkill -TERM -P "$pid" 2>/dev/null || true; kill -TERM "$pid" 2>/dev/null || true; done
  wait 2>/dev/null || true
}
trap cleanup EXIT INT TERM
(cd "$ROOT/backend" && exec .venv/bin/uvicorn app.main:app --reload --port 8000 --log-level warning) &
BACKEND=$!
(cd "$ROOT/frontend" && exec npm run dev -- --strictPort) &
FRONTEND=$!

say "Open http://localhost:5173   ($SIGNIN)   Ctrl+C to stop"
while kill -0 $BACKEND 2>/dev/null && kill -0 $FRONTEND 2>/dev/null; do sleep 1; done  # macOS bash 3.2 has no 'wait -n'
