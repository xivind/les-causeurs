#!/usr/bin/env bash
# Les Causeurs control script: the one entry point for checks, local runs and the container.
# Usage: ./causeurs.sh <command>
#   check      ruff, mypy, shellcheck and the tests; must pass before every commit (no secrets needed)
#   dev        run the app locally with auto-reload, at http://127.0.0.1:8000
#   simulate   try the Director's settings against a stand-in model (no tokens): simulate --help
#   demo       a short salon against the real model endpoint (costs tokens): demo --model <name>
#   up         build and start the container
#   down       stop the container
#   logs       follow the container's logs
#   backup     write a copy of the container's database to stdout: backup > causeurs.db
#   summary    have the Rapporteur sum up a stored salon, and print it (costs tokens): summary <salon>
#   diagnose   print how a salon went, and the log's warnings: diagnose [<salon>], or the newest
#   print-env  show which settings and secrets are set (names only, never values)
# Settings come from .env (or $CAUSEURS_ENV_FILE). Secrets come from .env or, with
# SECRETS_SOURCE=command, from the NAME=value lines printed by $SECRETS_COMMAND.
set -euo pipefail

CAUSEURS_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export CAUSEURS_ROOT
# shellcheck source=scripts/lib.sh
. "$CAUSEURS_ROOT/scripts/lib.sh"

cd "$CAUSEURS_ROOT"
case "${1:-}" in
  check)
    uv run ruff check --no-cache .
    uv run ruff format --no-cache --check .
    uv run mypy
    uv run shellcheck -x causeurs.sh scripts/lib.sh
    uv run pytest ;;
  dev)
    load_settings_and_secrets
    exec uv run uvicorn causeurs.web.app:create_app --factory --reload \
      --host 127.0.0.1 --port 8000 --log-config config/uvicorn_log_config.ini \
      --timeout-graceful-shutdown 3 ;;
  simulate)
    shift
    exec uv run python -m causeurs.cli.simulate "$@" ;;
  demo)
    load_settings_and_secrets
    shift
    exec uv run python -m causeurs.cli.demo "$@" ;;
  up)
    load_settings_and_secrets
    docker compose up --build --detach ;;
  down)
    docker compose down ;;
  logs)
    docker compose logs --follow ;;
  backup)
    docker compose exec -T app /app/.venv/bin/python -m causeurs.cli.backup ;;
  summary)
    shift
    docker compose exec -T app /app/.venv/bin/python -m causeurs.cli.summary "$@" ;;
  diagnose)
    shift
    docker compose exec -T app /app/.venv/bin/python -m causeurs.cli.diagnose "$@"
    printf '\n%s\n' "Warnings and errors in the container's log, the newest 20"
    docker compose logs --no-log-prefix app 2>&1 | newest_warnings 20 ;;
  print-env)
    load_settings_and_secrets
    for name in "${CAUSEURS_SECRETS[@]}"; do printf '%s set\n' "$name"; done ;;
  *)
    sed -n '3,14p' "$0" >&2
    exit 1 ;;
esac
