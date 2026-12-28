# MovieHub

MovieHub is a Persian-first (RTL), bilingual (English LTR) movie and TV discovery and social platform. This repository currently contains **Phases 0–2**: the architecture, database design, a running infrastructure foundation, and the authentication/user-management foundation (identity tables, Argon2id passwords, rotating refresh sessions, CSRF-protected cookies, Redis rate limiting, profile/preferences APIs, audit logging, and account deletion). No catalog, search, streaming, recommendations, social features, Watch Party, admin UI, or Telegram integration are implemented yet — those arrive phase by phase (see [docs/roadmap.md](docs/roadmap.md)).

> **Content rights:** MovieHub never assumes that metadata providers grant streaming or redistribution rights. It does not scrape unauthorized streaming sites, proxy protected video, circumvent DRM, or redistribute copyrighted media. Future playback is limited to authorized provider deep links or approved partner integrations. No provider credentials belong in this repository or in frontend code.

## What runs today (Phases 0–2)

- **One browser origin:** Nginx on `http://localhost:8080` routes `/api/*` and `/health/*` to FastAPI and everything else to Next.js.
- **Backend:** FastAPI (Python 3.13) with typed settings, structured JSON logs, request IDs, allowed-host checks, explicit CORS, uniform error envelopes, `/health/live` and `/health/ready`.
- **Identity and users (Phase 2):** Alembic revision `0001_identity_audit` creates `users`, `user_profiles`, `user_preferences`, `user_identities`, `auth_sessions`, and `audit_logs`. Layered `auth`, `users`, and `audit` modules under `backend/app/modules/` provide registration, login, refresh rotation with reuse detection, logout, CSRF-protected cookie auth (Bearer supported for non-browser clients), profile/preferences updates, account deletion/anonymization, Redis-backed hashed rate limiting, and audit logging. There is no frontend login UI yet (product UI is Phase 5).
- **Worker:** Celery worker and beat against Redis (logical DBs 1 and 2) with a dependency-free `system.ping` task; no scheduled jobs yet.
- **Data:** PostgreSQL 17 (with an isolated `moviehub_test` database for integration tests) and Redis 7.4 with AOF on named volumes. Only Nginx is published to the host.
- **Frontend:** Next.js 16 App Router, TypeScript strict, Tailwind CSS v4, shadcn/ui configuration, TanStack Query provider, and a minimal bilingual infrastructure status shell at `/fa` (default, RTL) and `/en` (LTR). It is not the Phase 5 product UI and shows no fake catalog.
- **Quality:** Ruff, mypy, ESLint, TypeScript, pytest unit + integration tests, Vitest, and Playwright smoke tests through Nginx.

More detail: [docs/architecture.md](docs/architecture.md) · [docs/database.md](docs/database.md) · [docs/roadmap.md](docs/roadmap.md).

## Quick start

Prerequisites: Docker Engine/Desktop with Compose v2+ (tested with Docker 29.6 and Compose v5.3), GNU Make, `openssl`, `curl`, and `jq` (for `make verify`). Host Python/Node are not needed for the containerized workflow.

```bash
make dev      # creates .env if absent, builds, starts, waits for health, prints URLs
make verify   # checks every service and the public HTTP endpoints
```

Then open:

| URL | Purpose |
| --- | --- |
| http://localhost:8080/fa | Persian infrastructure page (default, RTL) |
| http://localhost:8080/en | English infrastructure page (LTR) |
| http://localhost:8080/api/docs | FastAPI Swagger UI (development only) |
| http://localhost:8080/api/openapi.json | OpenAPI schema (development only) |
| http://localhost:8080/health/live | Liveness (no dependency checks) |
| http://localhost:8080/health/ready | Readiness (PostgreSQL + Redis; 200 or 503) |
| http://localhost:8080/nginx-health | Nginx internal health probe |

`GET /` redirects to `/fa`. The frontend's internal `GET /api/health` is only for the container healthcheck and is not exposed through Nginx (Nginx sends `/api/` to FastAPI).

`make dev` creates a local `.env` with mode `600` and random `POSTGRES_PASSWORD` / `JWT_SECRET` values when one does not exist. It never overwrites an existing `.env`. Plain `docker compose up --build --wait` also works once `.env` exists. After pulling or creating new migrations, run `make migrate` once against the running PostgreSQL.

## Phase 2 auth and user API

All routes are under the same origin (`http://localhost:8080/api/v1`). Cookie-authenticated mutations require `X-CSRF-Token` matching the non-HttpOnly `mh_csrf` cookie (fetch one with `GET /auth/csrf`). `Authorization: Bearer <access-token>` skips CSRF and takes precedence over cookies.

| Method & path | Purpose |
| --- | --- |
| `GET /auth/csrf` | Issue/rotate the CSRF cookie and return its token |
| `POST /auth/register` | Create account + profile/preferences + session; sets `mh_access`, `mh_refresh`, `mh_csrf` cookies and returns user + CSRF token |
| `POST /auth/login` | Login by username or email (case-insensitive); generic failure message to avoid account enumeration |
| `POST /auth/refresh` | Rotate the refresh session; replaying a revoked refresh token revokes all active sessions for that user |
| `POST /auth/logout` | Revoke the current session (from refresh token, or access token when refresh is absent); clears cookies; idempotent |
| `GET /users/me` | Current user with profile and preferences (requires auth) |
| `PATCH /users/me/profile` | Update display name, bio, avatar/banner URLs, locale, visibility (cookie auth requires CSRF) |
| `PATCH /users/me/preferences` | Update locale, region, spoiler level, autoplay/reduced-motion/recommendation flags |
| `DELETE /users/me` | Verify current password, revoke all sessions, remove identities, anonymize user/profile/preferences, clear cookies |

Security defaults: Argon2id password hashes; HS256 access JWT (15 minutes, `iss=moviehub`, `aud=moviehub-api`) plus opaque refresh token (30 days) stored only as a SHA-256 hash in `auth_sessions`; `mh_access` (`Path=/`, HttpOnly), `mh_refresh` (`Path=/api/v1/auth`, HttpOnly), `mh_csrf` (`Path=/`, readable by JS); `SameSite=Lax` and `Secure` when `APP_ENV=production`. Redis fixed-window rate limits cover registration (by IP hash), login (by IP hash and identifier), and refresh (by IP hash) with `429 rate_limited` + `Retry-After`; keys are HMAC-SHA-256 digests, never raw IPs/identifiers. Audit rows (`audit_logs`) hash IPs with HMAC-SHA-256 and never store passwords, emails, raw tokens, or raw IPs.

Admin bootstrap uses the server-side CLI (no default admin password, no public endpoint):

```bash
docker compose exec -T backend python -m app.cli promote-admin <username-or-email>
```

It promotes only an existing active user, is idempotent, and writes an `admin.bootstrap_promoted` audit row.

## Services

| Compose service | Image / build | Healthcheck | Notes |
| --- | --- | --- | --- |
| `postgres` | `infra/postgres/Dockerfile` (`postgres:17-bookworm` + init script) | `pg_isready` | Creates `moviehub_test` on first initialization; UTC |
| `redis` | `redis:7.4-alpine` | `redis-cli ping` | AOF everysec; internal only |
| `backend` | `backend/Dockerfile`, target `dev` | `/health/live` via Python `urllib` | Request-scoped DB/Redis clients; never runs migrations |
| `worker` | `backend/Dockerfile`, target `dev` | Celery `inspect ping` | `--pool=solo --concurrency=1`; `system.ping` only |
| `scheduler` | `backend/Dockerfile`, target `dev` | `/proc/1/cmdline` contains `celery.*beat` | Beat schedule empty so far |
| `frontend` | `frontend/Dockerfile`, target `dev` | internal `/api/health` on port 3000 | Next.js dev server |
| `nginx` | `infra/nginx/Dockerfile` (`nginx:1.30.9-alpine`) | `/nginx-health` | Publishes `${NGINX_PORT:-8080}:80`; resolves upstreams via Docker DNS |
| `migrate` (`tools` profile) | `backend/Dockerfile`, target `dev` | — | One-shot `alembic upgrade head`; includes revision `0001_identity_audit` |
| `e2e` (`tools` profile) | `frontend/Dockerfile.e2e` | — | Playwright 1.66.1 tool image with bundled browsers; not an application image |

PostgreSQL and Redis are not published to the host. Use `docker compose exec postgres psql -U moviehub -d moviehub` or a temporary port-forward if needed.

## Make targets

| Target | What it does |
| --- | --- |
| `make dev` | Runs `scripts/dev.sh`: validates Docker, creates `.env` if missing, `docker compose up --build --detach --wait`, checks `/health/ready`, prints URLs |
| `make down` | Stops and removes containers and the network; named data volumes are kept |
| `make logs` | Follows logs from all services |
| `make ps` | Shows all containers and health state |
| `make migrate` | Runs the one-shot Alembic service (`alembic upgrade head`, revision `0001_identity_audit`) |
| `make check` | Ruff format check, Ruff lint, mypy (backend) and ESLint, `tsc --noEmit` (frontend) in rebuilt containers |
| `make test` | Backend pytest (unit + real-stack integration) and frontend Vitest in rebuilt containers; requires the stack running |
| `make test-e2e` | Playwright smoke tests through Nginx in the dedicated `e2e` tool container |
| `make verify` | Runs `scripts/verify.sh` against the running stack through `http://localhost:8080` |
| `make build-prod` | Builds production image targets `moviehub-backend:prod` and `moviehub-frontend:prod` |

## Environment variables

`.env.example` is the committed template; `.env` is local-only, generated by `make dev`, mode `600`, and ignored by git and Docker build contexts. Never put real secrets in `.env.example`.

| Variable | Default / source | Purpose |
| --- | --- | --- |
| `POSTGRES_USER` | `moviehub` | PostgreSQL role and database owner |
| `POSTGRES_PASSWORD` | blank in example; generated hex by `make dev` | Required. Embedded in connection URLs, so use URL-safe characters |
| `POSTGRES_DB` | `moviehub` | Primary database; the init script also creates `${POSTGRES_DB}_test` |
| `JWT_SECRET` | blank in example; generated hex by `make dev` | Required server-side signing secret (≥ 32 chars); signs access JWTs and keys HMACs for IP hashes and rate-limit keys |
| `LOG_LEVEL` | `INFO` | Backend/worker/scheduler log level |
| `CORS_ALLOWED_ORIGINS` | empty | Comma-separated explicit origins; wildcard `*` is rejected. Same-origin traffic through Nginx needs no CORS entry |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1,nginx,testserver` | Comma-separated Host allowlist; `*` and empty lists are rejected |
| `NGINX_PORT` | `8080` | Host port published by Nginx |
| `ACCESS_TOKEN_TTL_SECONDS`, `REFRESH_TOKEN_TTL_SECONDS` | `900`, `2592000` (commented defaults) | Access JWT / refresh session lifetimes; bounds enforced by settings |
| `AUTH_RATE_LIMIT_ENABLED` | `true` (commented default) | Enable Redis rate limiting for auth endpoints |
| `AUTH_LOGIN_MAX_ATTEMPTS`, `AUTH_LOGIN_WINDOW_SECONDS` | `10`, `900` | Login limits per IP hash and per normalized identifier |
| `AUTH_REGISTER_MAX_ATTEMPTS`, `AUTH_REGISTER_WINDOW_SECONDS` | `5`, `3600` | Registration limit per IP hash |
| `AUTH_REFRESH_MAX_ATTEMPTS`, `AUTH_REFRESH_WINDOW_SECONDS` | `60`, `300` | Refresh limit per IP hash |
| `TMDB_API_KEY` | commented out | Reserved for Phase 3; not loaded yet |
| `TELEGRAM_BOT_TOKEN` | commented out | Reserved for Phase 12; not loaded yet |

Compose supplies derived, non-secret application settings to containers: `APP_ENV=development`, `DATABASE_URL` (PostgreSQL logical database `moviehub`), `TEST_DATABASE_URL` (`moviehub_test`), `REDIS_URL` (`/0` cache/rate-limit state), `TEST_REDIS_URL` (`/15`), `CELERY_BROKER_URL` (`/1`), `CELERY_RESULT_BACKEND` (`/2`), and `NO_PROXY` for internal hosts. Secrets are passed as individual environment entries, never by mounting `.env` or baking it into images.

Phases 0–2 require **no third-party API keys**. Production mode enforces stronger guards (no docs, no wildcard hosts/CORS, explicit allowlists); see `backend/app/core/config.py` and its tests.

## Repository layout

```text
backend/                 FastAPI app, tests, Alembic config, Dockerfile
  app/
    main.py              application factory
    cli.py               server-side admin bootstrap CLI (`promote-admin`)
    core/                config, logging, middleware, errors, UTC helper
    api/                 health router and /api/v1 router mount
    db/                  declarative base/mixins, async session factory, engine, Redis client
    modules/
      auth/              security, cookies, rate limiting, sessions, dependencies, router
      users/             models, schemas, repository, service, router
      audit/             audit model and repository
    services/readiness.py  readiness probing
    worker/              Celery app and ping task
  migrations/            Alembic environment + versions/0001_identity_audit.py
  tests/                 unit tests and integration/ real-stack tests (auth, users, rate limits, CLI, migrations)
frontend/                Next.js app, tests, Playwright smoke, Dockerfiles
  src/app/[locale]/      bilingual infrastructure status page
  src/app/api/health/    internal container health route
  src/components/        providers, readiness panel, Button primitive
  src/i18n/, messages/   locale config and fa/en messages
  e2e/                   Playwright smoke tests
  vitest.config.mts, playwright.config.ts
infra/
  nginx/                 reverse proxy image and config
  postgres/              PostgreSQL image with test-DB init script
scripts/dev.sh           idempotent bootstrap and startup
scripts/verify.sh        running-stack verification
docs/                    architecture.md, database.md, roadmap.md
.github/workflows/ci.yml GitHub Actions foundation job (passes on GitHub Actions)
docker-compose.yml, Makefile, .env.example
```

## Development workflow note: images bake the source

Compose deliberately has **no host bind mounts** for source code. On the development machine used for Phase 1 (macOS), Docker Desktop could not create bind mounts under `~/Desktop` (`mkdir /host_mnt/Users/.../Desktop: operation not permitted`), so the development images copy the source at build time. Consequences:

- There is **no live reload** for backend or frontend source edits. After editing code, run `make dev` (or `docker compose up --build -d <service>`) to rebuild and restart. `make check`, `make test`, and `make test-e2e` rebuild the relevant image before running.
- The database and Redis still use named volumes, so their data persists across rebuilds and `make down`.
- If you later reintroduce bind mounts on another host, verify Docker Desktop file-sharing permissions first; the Compose file and `.dockerignore` files are otherwise standard.

## Testing and quality gates

Run the stack first (`make dev`), then:

```bash
make check       # backend: ruff format --check, ruff check, mypy; frontend: eslint, tsc
make test        # backend: pytest (unit + integration); frontend: vitest
make test-e2e    # Playwright smoke via Nginx from the e2e tool image
make verify      # HTTP + container health checks
```

- Backend tests include unit tests for password hashing/tokens/cookies/schemas/settings and real-stack integration tests against `moviehub_test` (PostgreSQL) and Redis logical database `15`: migration downgrade to base + upgrade to head with constraint/index assertions, registration/login/refresh/reuse-detection/logout, CSRF and Bearer behavior, profile/preferences validation, account deletion/re-registration, Redis rate-limit keys and `Retry-After`, audit privacy (hashed IPs, no secrets), admin CLI, readiness, and a Celery `system.ping` round trip. Guards refuse to run against the development database or a non-test Redis database.
- Frontend unit tests cover locale configuration and the readiness panel states (ready, degraded 503, unreachable, invalid payload, retry recovery) with mocked `fetch`. There are no frontend auth flows yet.
- E2E smoke tests load `/` → `/fa` redirect, Persian RTL, English LTR, live readiness through Nginx, and locale switching using Chromium from `mcr.microsoft.com/playwright:v1.66.1-noble` (browsers are bundled in that image; no browser CDN download is required at build time).
- Production targets build locally with `make build-prod`; they run as non-root `app` (uid 1001). Production TLS/deployment is Phase 13.

The GitHub Actions workflow `.github/workflows/ci.yml` runs the same targets on `ubuntu-latest` for pushes to `main` and pull requests. The initial `main` run passed every step on 2026-12-28 with no failures: [run 52249304563](https://github.com/D-A-R-93/MovieHub/actions/runs/52249304563).

## Troubleshooting

| Symptom | Cause / fix |
| --- | --- |
| `The Docker daemon is not reachable` | Start Docker Desktop / the Docker service and confirm `docker info` succeeds. |
| Image pulls fail with Docker Hub token timeouts | Transient registry/network issue; re-run `make dev`. |
| First `make test-e2e` takes a long time | It pulls the multi-GB Playwright base image from MCR; later runs use the cached image. The build avoids Playwright's separate browser CDN, whose downloads can be geo-blocked. |
| Port 8080 already in use | Set `NGINX_PORT` in `.env` (e.g. `8090`), run `make dev`, and use `http://localhost:8090` (or `BASE_URL=http://localhost:8090 make verify`). |
| `/health/ready` returns 503 while `/health/live` returns 200 | Expected when PostgreSQL or Redis is deliberately stopped or still starting. Check `docker compose ps`, `make logs`, and dependency health; backend stays up because its Compose healthcheck uses liveness. The response names only which component is `unavailable`. |
| Code edits do not appear | Dev images bake source (see above); run `make dev` or rebuild the service. |
| Need a completely clean local state | `docker compose --profile tools down -v` **deletes the local PostgreSQL and Redis volumes**. Phase 1 holds no important data, but the command is destructive; run it only when a reset is intended. |
| Tests fail with a database/Redis guard error | Tests only connect to `*_test` databases and Redis DB 15. Check `.env` and `TEST_DATABASE_URL` / `TEST_REDIS_URL` rather than pointing tests at dev data. |
| `make down` then `make dev` loses nothing | `make down` keeps named volumes. Only `down -v` removes data. |

## Known limitations in Phases 0–2

- Product features beyond identity/users are not implemented yet: no catalog, search, streaming, player, watchlists, recommendations, social features, Watch Party, admin UI, or Telegram integration. Only the Phase 2 identity/audit tables exist beyond Alembic bookkeeping.
- No frontend authentication screens yet; auth/user APIs are JSON endpoints exercised by backend tests and curl.
- Refresh tokens are opaque per-session credentials (not classic JWT refresh tokens); this is intentional so reuse detection and server-side revocation are authoritative.
- Local environment is HTTP only on `localhost:8080`, so cookies are not `Secure` locally (they are `Secure` when `APP_ENV=production`); TLS/HSTS and production deployment hardening are Phase 13.
- No email verification, password-reset, OAuth, or Telegram identity flows yet (email verification field exists; OAuth/Telegram arrive in later phases).
- No live reload in local Compose because source is baked into images (macOS Desktop bind-mount restriction).
- Celery worker is intentionally single-concurrency with one ping task; beat has no schedule.
- Tooling warnings accepted so far: ESLint 9 emits an upstream deprecation warning (ESLint 10 is not yet compatible with `eslint-config-next` plugin peers); Starlette's `TestClient` emits a deprecation warning about `httpx` (migrating to `httpx2` requires an explicit dependency decision).
- Postgres/Redis are internal-only; there is no published port for GUI clients by default.

## Phase 3 starting point

Phase 3 starts only after Phase 2 is accepted. Implement TMDB metadata integration and the catalog schema in a new Alembic revision (`titles`, `movies`, `tv_shows`, translations, genres, people, credits, seasons, episodes, external IDs/ratings/videos, `catalog_sync_runs`, and catalog-linked user favorites) as specified in [docs/database.md](docs/database.md). Keep the TMDB API key server-side only, implement a fake/offline adapter path for tests when the key is absent, document required configuration, and respect TMDB attribution/terms; never scrape unauthorized streaming sites or store protected media. Do not begin Phase 4 search/UI work until Phase 3 tests pass.
