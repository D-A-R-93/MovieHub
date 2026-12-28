#!/usr/bin/env bash
# Bootstraps .env when missing, then builds and starts the full local stack.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

ENV_FILE="$ROOT_DIR/.env"
ENV_EXAMPLE="$ROOT_DIR/.env.example"

if ! command -v docker >/dev/null 2>&1; then
  echo "docker is not installed or not on PATH." >&2
  exit 1
fi

if ! command -v openssl >/dev/null 2>&1; then
  echo "openssl is required to generate local secrets." >&2
  exit 1
fi

if ! docker info >/dev/null 2>&1; then
  echo "The Docker daemon is not reachable. Start Docker Desktop or the Docker service, then re-run 'make dev'." >&2
  exit 1
fi

generate_env() {
  local tmp password jwt
  password="$(openssl rand -hex 24)"
  jwt="$(openssl rand -hex 48)"
  tmp="$(mktemp "${ROOT_DIR}/.env.tmp.XXXXXX")"

  {
    while IFS= read -r line || [[ -n "$line" ]]; do
      case "$line" in
        POSTGRES_PASSWORD=*)
          printf 'POSTGRES_PASSWORD=%s\n' "$password"
          ;;
        JWT_SECRET=*)
          printf 'JWT_SECRET=%s\n' "$jwt"
          ;;
        *)
          printf '%s\n' "$line"
          ;;
      esac
    done < "$ENV_EXAMPLE"
  } > "$tmp" || {
    rm -f "$tmp"
    return 1
  }

  chmod 600 "$tmp"
  mv -f "$tmp" "$ENV_FILE" || {
    rm -f "$tmp"
    return 1
  }
}

if [[ ! -f "$ENV_FILE" ]]; then
  umask 077
  generate_env
  echo "Created .env with generated local credentials (mode 600)."
fi

if ! docker compose up --build --detach --wait --wait-timeout "${WAIT_TIMEOUT:-300}"; then
  echo "The stack did not become healthy. Recent diagnostics:" >&2
  docker compose ps --all >&2 || true
  docker compose logs --no-color --tail=80 >&2 || true
  exit 1
fi

port="$(grep -E '^NGINX_PORT=' "$ENV_FILE" | tail -n 1 | cut -d= -f2- || true)"
port="${port:-8080}"
base_url="http://localhost:${port}"

if command -v curl >/dev/null 2>&1; then
  if ! curl --noproxy '*' --fail --silent --show-error --max-time 10 "${base_url}/health/ready" >/dev/null; then
    echo "Containers are running but ${base_url}/health/ready is not reachable through Nginx." >&2
    exit 1
  fi
fi

cat <<EOF
MovieHub foundation stack is running.
  App (Persian)   ${base_url}/fa
  App (English)   ${base_url}/en
  API docs        ${base_url}/api/docs
  Health (live)   ${base_url}/health/live
  Health (ready)  ${base_url}/health/ready

Next steps: 'make verify', 'make test', 'make test-e2e', 'make logs', 'make down'
EOF
