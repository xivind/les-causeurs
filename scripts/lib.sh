# shellcheck shell=bash
# Shared functions for causeurs.sh. Source it; do not run it.
# Exit codes: 2 a settings problem (no .env, a bad line, a wrong SECRETS_SOURCE),
#             3 a missing or unexpected secret.

# The secrets every installation needs. Nothing starts without them.
CAUSEURS_SECRETS=(
  CAUSEURS_PASSWORD
  CAUSEURS_SESSION_SECRET
  CAUSEURS_MODEL_API_KEY
)

die() {
  local code="$1"
  shift
  printf 'causeurs: %s\n' "$*" >&2
  exit "$code"
}

# export_lines <source name> [allowed names...]: read NAME=value lines from stdin and
# export them. Lines are data, never run as code. With allowed names, any other name fails.
export_lines() {
  local source="$1" line name
  shift
  while IFS= read -r line || [ -n "$line" ]; do
    case "$line" in '' | '#'*) continue ;; esac
    [[ "$line" =~ ^[A-Z_][A-Z0-9_]*= ]] || die 2 "$source: not a NAME=value line: ${line%%=*}"
    name="${line%%=*}"
    if [ "$#" -gt 0 ] && [[ " $* " != *" $name "* ]]; then
      die 3 "$source: may only set the secrets, not $name"
    fi
    export "$name=${line#*=}"
  done
}

load_settings_and_secrets() {
  local env_file="${CAUSEURS_ENV_FILE:-$CAUSEURS_ROOT/.env}" name
  local label="$env_file"
  [ -f "$env_file" ] || die 2 "no $env_file: copy .env.example to .env and fill it in"
  export_lines "$label" <"$env_file"
  case "${SECRETS_SOURCE:-env}" in
    env) ;;
    command)
      [ -x "${SECRETS_COMMAND:-}" ] || die 2 "SECRETS_COMMAND must be an executable file"
      export_lines "SECRETS_COMMAND" "${CAUSEURS_SECRETS[@]}" < <("$SECRETS_COMMAND") ;;
    *) die 2 "SECRETS_SOURCE must be env or command" ;;
  esac
  for name in "${CAUSEURS_SECRETS[@]}"; do
    [ -n "${!name:-}" ] || die 3 "$name is empty"
  done
}

# newest_warnings <count>: from log lines on stdin, the last warnings and errors, or "none".
newest_warnings() {
  local found
  found="$(grep -E '^[0-9-]+ [0-9:]+ - (WARNING|ERROR|CRITICAL) - ' | tail -n "$1")" || true
  printf '%s\n' "${found:-none}"
}
