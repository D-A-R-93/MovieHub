#!/usr/bin/env bash
# Verifies the running foundation stack through its public Nginx origin and
# checks that every long-running Compose service reports healthy.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

for tool in curl jq docker; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    echo "$tool is required to run verification." >&2
    exit 1
  fi
done

port="${NGINX_PORT:-}"
if [[ -z "$port" && -f .env ]]; then
  port="$(grep -E '^NGINX_PORT=' .env | tail -n 1 | cut -d= -f2- || true)"
fi
port="${port:-8080}"
BASE_URL="${BASE_URL:-http://localhost:${port}}"

failures=0

pass() {
  printf '  ok   %s\n' "$1"
}

fail() {
  printf '  FAIL %s\n' "$1" >&2
  failures=$((failures + 1))
}

expect_eq() {
  local description="$1" expected="$2" actual="$3"
  if [[ "$actual" == "$expected" ]]; then
    pass "$description"
  else
    fail "$description (expected '$expected', got '$actual')"
  fi
}

expect_match() {
  local description="$1" pattern="$2" haystack="$3"
  if grep -Eq -- "$pattern" <<<"$haystack"; then
    pass "$description"
  else
    fail "$description (pattern '$pattern' not found)"
  fi
}

expect_jq() {
  local description="$1" filter="$2" json="$3"
  if jq -e -- "$filter" >/dev/null 2>&1 <<<"$json"; then
    pass "$description"
  else
    fail "$description (jq filter '$filter' did not match)"
  fi
}

http_status() {
  curl --noproxy '*' --silent --show-error --max-time 10 -o /dev/null -w '%{http_code}' "$1"
}

http_body() {
  curl --noproxy '*' --silent --show-error --max-time 15 "$1"
}

echo "Checking Compose services"
for service in postgres redis backend worker scheduler frontend nginx; do
  container_id="$(docker compose ps -q "$service" 2>/dev/null || true)"
  if [[ -z "$container_id" ]]; then
    fail "$service container is not running"
    continue
  fi
  health="$(docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$container_id")"
  expect_eq "$service is healthy" "healthy" "$health"
done

echo "Checking HTTP endpoints at ${BASE_URL}"
live_status="$(http_status "$BASE_URL/health/live")"
live_body="$(http_body "$BASE_URL/health/live")"
expect_eq "GET /health/live returns 200" "200" "$live_status"
expect_jq "GET /health/live payload is status=ok" '.status == "ok"' "$live_body"

ready_status="$(http_status "$BASE_URL/health/ready")"
ready_body="$(http_body "$BASE_URL/health/ready")"
expect_eq "GET /health/ready returns 200" "200" "$ready_status"
expect_jq "GET /health/ready reports database and redis ready" \
  '.status == "ready" and .checks.database == "ok" and .checks.redis == "ok"' \
  "$ready_body"

expect_eq "Nginx internal health endpoint returns 200" "200" "$(http_status "$BASE_URL/nginx-health")"

openapi_body="$(http_body "$BASE_URL/api/openapi.json")"
expect_jq "OpenAPI document is served outside production" \
  '.info.title == "MovieHub API" and (.paths | has("/health/ready"))' \
  "$openapi_body"

api_404_status="$(http_status "$BASE_URL/api/v1/does-not-exist")"
api_404_body="$(http_body "$BASE_URL/api/v1/does-not-exist")"
expect_eq "Unknown API route returns 404" "404" "$api_404_status"
expect_jq "Unknown API route uses the error envelope with a request_id" \
  '.error.code == "not_found" and (.error.request_id | type == "string")' \
  "$api_404_body"

catalog_status="$(http_status "$BASE_URL/api/v1/titles?locale=en&limit=1")"
catalog_body="$(http_body "$BASE_URL/api/v1/titles?locale=en&limit=1")"
expect_eq "GET /api/v1/titles returns 200" "200" "$catalog_status"
expect_jq "Catalog API returns the paginated envelope (database migrated)" \
  '(.items | type == "array") and (has("next_cursor"))' \
  "$catalog_body"

internal_health_status="$(http_status "$BASE_URL/api/health")"
internal_health_body="$(http_body "$BASE_URL/api/health")"
expect_eq "Internal frontend /api/health route is not exposed through Nginx" "404" "$internal_health_status"
expect_jq "Nginx routes /api/ to FastAPI rather than Next.js" \
  '.error.code == "not_found"' \
  "$internal_health_body"

fa_html="$(http_body "$BASE_URL/fa")"
en_html="$(http_body "$BASE_URL/en")"
expect_match "Persian page declares lang=fa" '<html[^>]*lang="fa"' "$fa_html"
expect_match "Persian page declares dir=rtl" '<html[^>]*dir="rtl"' "$fa_html"
expect_match "English page declares lang=en" '<html[^>]*lang="en"' "$en_html"
expect_match "English page declares dir=ltr" '<html[^>]*dir="ltr"' "$en_html"

attribution_pattern='This product uses the TMDB API but is not endorsed or certified by TMDB\.'
expect_match "Persian page renders the TMDB attribution" "$attribution_pattern" "$fa_html"
expect_match "English page renders the TMDB attribution" "$attribution_pattern" "$en_html"

for route in /fa/search /en/search "/en/search?q=matrix" /fa/status /en/status /fa/titles/does-not-exist /en/people/does-not-exist; do
  route_status="$(http_status "$BASE_URL$route")"
  expect_eq "GET $route returns 200" "200" "$route_status"
done

fa_search_html="$(http_body "$BASE_URL/fa/search")"
en_search_html="$(http_body "$BASE_URL/en/search")"
expect_match "Persian search route declares lang=fa" '<html[^>]*lang="fa"' "$fa_search_html"
expect_match "Persian search route declares dir=rtl" '<html[^>]*dir="rtl"' "$fa_search_html"
expect_match "English search route declares lang=en" '<html[^>]*lang="en"' "$en_search_html"
expect_match "English search route declares dir=ltr" '<html[^>]*dir="ltr"' "$en_search_html"

redirect_info="$(curl --noproxy '*' --silent --show-error --max-time 10 -o /dev/null -w '%{http_code} %{redirect_url}' "$BASE_URL/")"
redirect_status="${redirect_info%% *}"
redirect_target="${redirect_info#* }"
if [[ "$redirect_status" =~ ^30[78]$ && "$redirect_target" == */fa ]]; then
  pass "GET / redirects to /fa"
else
  fail "GET / redirects to /fa (got '$redirect_info')"
fi

unknown_status="$(http_status "$BASE_URL/zz")"
expect_eq "Unknown locale route returns 404" "404" "$unknown_status"
unknown_nested_status="$(http_status "$BASE_URL/zz/search")"
expect_eq "Unknown locale nested route returns 404" "404" "$unknown_nested_status"

echo
if (( failures > 0 )); then
  echo "Verification FAILED with ${failures} problem(s)." >&2
  exit 1
fi

echo "All verification checks passed."
