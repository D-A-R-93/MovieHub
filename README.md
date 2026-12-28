# MovieHub

MovieHub is a Persian-first (RTL), bilingual (English LTR) movie and TV discovery and social platform. This repository currently contains **Phases 0–4**: the architecture, database design, a running infrastructure foundation, the authentication/user-management foundation, the TMDB-backed catalog foundation (schema, sync service, provider adapter, and public read API), and the search/filter discovery backend (PostgreSQL full-text/trigram indexes, search/people endpoints, and browse filters). Catalog/search UI pages, streaming sources/player, personalization, Watch Party, social features, admin UI, and Telegram integration are not implemented yet — they arrive phase by phase (see [docs/roadmap.md](docs/roadmap.md)).

> **Content rights and TMDB attribution:** MovieHub never assumes that metadata providers grant streaming or redistribution rights. It does not scrape unauthorized streaming sites, proxy protected video, circumvent DRM, or redistribute copyrighted media. Catalog phases store only metadata, artwork URLs, and official video references (trailers/clips) obtained through the TMDB API; metadata is not permission to stream full titles. This product uses the TMDB API but is not endorsed or certified by TMDB. No provider credentials belong in this repository, frontend code, or logs.

## What runs today (Phases 0–4)

- **One browser origin:** Nginx on `http://localhost:8080` routes `/api/*` and `/health/*` to FastAPI and everything else to Next.js.
- **Backend:** FastAPI (Python 3.13) with typed settings, structured JSON logs, request IDs, allowed-host checks, explicit CORS, uniform error envelopes, `/health/live` and `/health/ready`.
- **Identity and users (Phase 2):** Alembic revision `0001_identity_audit` creates `users`, `user_profiles`, `user_preferences`, `user_identities`, `auth_sessions`, and `audit_logs`. Layered `auth`, `users`, and `audit` modules under `backend/app/modules/` provide registration, login, refresh rotation with reuse detection, logout, CSRF-protected cookie auth (Bearer supported for non-browser clients), profile/preferences updates, account deletion/anonymization, Redis-backed hashed rate limiting, and audit logging.
- **Catalog and TMDB integration (Phase 3):** Alembic revision `0002_catalog` creates the catalog tables (`titles`, `movies`, `tv_shows`, translations, genres, people, credits, seasons, episodes, external IDs, external ratings, videos, `catalog_sync_runs`) plus `user_favorites`, `user_favorite_genres`, and `user_favorite_people`. A server-side TMDB adapter (`app/integrations/tmdb/`) sits behind a normalized provider interface, and `app/modules/catalog/` provides idempotent sync (full/incremental/refresh) plus public read endpoints for titles, movies, TV shows, seasons, episodes, genres, people, credits, external ratings, and videos.
- **Search and discovery backend (Phase 4):** Alembic revision `0003_search_indexes` enables `pg_trgm`, creates the immutable SQL normalizer `mh_search_normalize(text)` (NFKD decomposition plus diacritic/harakat/tatweel/ZWNJ/bidi-control removal, Arabic-to-Persian letter folding, lowercasing, whitespace collapse), and adds 9 GIN full-text/trigram indexes on original and localized title/person names and title overviews. Public endpoints `GET /api/v1/search` and `GET /api/v1/search/people` rank results by relevance (with locale weights and exact-title boosts) or browse sort allowlists; `GET /api/v1/titles`, `/movies`, and `/tv-shows` add filters for genre, year range, minimum rating, original language, and kind. Query construction is fully parameterized, cursors are bound to the request context by a fingerprint, and Persian/Arabic normalization is mirrored in Python with a database parity test. No catalog/search frontend UI exists yet.
- **Worker:** Celery worker and beat against Redis (logical DBs 1 and 2) with `system.ping` and `catalog.sync_tmdb` tasks; beat has no scheduled jobs yet.
- **Data:** PostgreSQL 17 (with an isolated `moviehub_test` database for integration tests) and Redis 7.4 with AOF on named volumes. Only Nginx is published to the host.
- **Frontend:** Next.js 16 App Router, TypeScript strict, Tailwind CSS v4, shadcn/ui configuration, TanStack Query provider, and a minimal bilingual infrastructure status shell at `/fa` (default, RTL) and `/en` (LTR). It is not the Phase 5 product UI and shows no fake catalog.
- **Quality:** Ruff, mypy, ESLint, TypeScript, pytest unit + integration tests, Vitest, and Playwright smoke tests through Nginx.

More detail: [docs/architecture.md](docs/architecture.md) · [docs/database.md](docs/database.md) · [docs/roadmap.md](docs/roadmap.md).

## Quick start

Prerequisites: Docker Engine/Desktop with Compose v2+ (tested with Docker 29.6 and Compose v5.3), GNU Make, `openssl`, `curl`, and `jq` (for `make verify`). Host Python/Node are not needed for the containerized workflow.

```bash
make dev      # creates .env if absent, builds, starts, waits for health, prints URLs
make migrate  # applies Alembic revisions 0001_identity_audit, 0002_catalog, and 0003_search_indexes
make verify   # checks every service and the public HTTP endpoints
```

`make dev` does not run migrations; run `make migrate` after pulling or adding a revision. Without a TMDB key the catalog read API returns empty pages and sync reports `not_configured` (see below).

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

`make dev` creates a local `.env` with mode `600` and random `POSTGRES_PASSWORD` / `JWT_SECRET` values when one does not exist. It never overwrites an existing `.env`. Plain `docker compose up --build --wait` also works once `.env` exists.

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

## Phase 3 catalog API

Public read routes under `/api/v1` (no authentication required). Collection responses use the envelope `{"items": [...], "next_cursor": "<opaque>" | null}`.

| Method & path | Purpose |
| --- | --- |
| `GET /titles` | All canonical titles, ordered by popularity then id |
| `GET /titles/{identifier}` | Title detail by UUID or canonical/alias slug |
| `GET /titles/{identifier}/credits` | Title cast/crew credits (cast first, then crew by billing/department order) |
| `GET /titles/{identifier}/external-ratings` | Sourced ratings such as TMDB (separate from future user ratings) |
| `GET /titles/{identifier}/videos` | Official video references (e.g. YouTube trailers/clips) |
| `GET /movies`, `GET /movies/{identifier}` | Movie-only listings/detail; the detail route returns 404 for a TV show |
| `GET /tv-shows`, `GET /tv-shows/{identifier}` | TV-only listings/detail; the detail route returns 404 for a movie |
| `GET /tv-shows/{identifier}/seasons` | Seasons of a TV show ordered by season number |
| `GET /seasons/{season_id}`, `GET /seasons/{season_id}/episodes` | Season detail and episode list ordered by episode number |
| `GET /episodes/{episode_id}` | Episode detail by UUID |
| `GET /genres`, `GET /genres/{identifier}` | Genre list/detail by slug or UUID |
| `GET /people`, `GET /people/{identifier}` | People list/detail by UUID or slug, including aliases |
| `GET /people/{identifier}/credits` | Titles credited to a person |

Query parameters:

- `locale=fa|en` (default `fa`) selects the preferred translation. Fallback order is requested locale → original language when a translation exists → `en` → `fa` → any available translation → original source title; each response reports the `localized_locale` actually used. For people, the original name is the source fallback; genres fall back to slug; seasons/episodes fall back to English/numbered labels.
- `limit=1..100` (default `20`) and `cursor` implement keyset pagination. Cursors are opaque base64url JSON payloads tied to each endpoint's sort key; malformed, tampered, or cross-endpoint cursors return `400 invalid_cursor` and never expose SQL or internal values.
- Cache headers: successful catalog reads send `Cache-Control: public, max-age=60`. Errors use the uniform envelope with `Cache-Control: no-store`; missing resources return `404 not_found` and validation errors return `422 validation_error`.
- Merged alias rows redirect resolution to their canonical target; soft-deleted titles/people are excluded from listings and detail lookups.

TMDB sync configuration:

- Set `TMDB_API_KEY` in the server-side `.env`; it is passed only to backend/worker/scheduler containers and is never returned by an API, logged, or placed in frontend code. Optional tuning: `TMDB_BASE_URL`, `TMDB_IMAGE_BASE_URL`, `TMDB_TIMEOUT_SECONDS`, `TMDB_MAX_RETRIES`, `TMDB_RETRY_BACKOFF_SECONDS`, `TMDB_MIN_REQUEST_INTERVAL_SECONDS`, `TMDB_SYNC_PAGES`.
- Run a sync in the backend container (same service layer and code as the Celery task `catalog.sync_tmdb`):

```bash
docker compose exec -T backend python -m app.cli sync-catalog incremental
docker compose exec -T backend python -m app.cli sync-catalog full
docker compose exec -T backend python -m app.cli sync-catalog refresh
```

  `incremental` fetches one page of TMDB popular movies and TV shows; `full` fetches popular and top-rated lists up to `TMDB_SYNC_PAGES` pages; `refresh` re-fetches titles already linked by `title_external_ids`. Sync is idempotent per `(provider, media_type, external_id)`, updates titles in place, ingests en/fa/original translations where TMDB provides them, canonical TMDB genres, credits, official YouTube videos, and TV seasons/episodes. Each run is recorded in `catalog_sync_runs` with `succeeded`, `partial`, or `failed` status and sanitized error summaries.
- With no `TMDB_API_KEY`, the CLI and task return a `not_configured` result (CLI exit code `1`, stderr names `TMDB_API_KEY`), create no sync run, and store no synthetic data. Missing/failed provider calls do not wipe existing catalog rows.
- The adapter is covered by deterministic fixtures and HTTP-client unit tests; live TMDB requests have not been exercised in automated tests without a configured real key.

## Phase 4 search and discovery API

All routes are public (`GET`, no authentication), live under `/api/v1`, return the paginated envelope `{"items": [...], "next_cursor": "<opaque>" | null}`, and send `Cache-Control: public, max-age=60` on success. Errors use the uniform envelope with `Cache-Control: no-store`.

| Method & path | Purpose |
| --- | --- |
| `GET /search` | Ranked title search (`q` required) with optional filters and sort allowlist |
| `GET /search/people` | Ranked person-name search (`q` required), excluding merged aliases |
| `GET /titles` | Browse all canonical titles with filters and sort allowlist |
| `GET /movies`, `GET /tv-shows` | Kind-specific browse with the same filters and sort allowlist |

Parameters:

- `q` (required on search endpoints; 1–200 characters): query text is normalized with the same rules in SQL and Python: NFKD decomposition, removal of combining marks/harakat/tatweel/ZWNJ/bidi controls, Arabic-to-Persian folding (`ي→ی`, `ك→ک`, `ة→ه`, `أ/إ/آ/ٱ→ا`, `ى/ئ→ی`, `ؤ→و`, `ء` removed), lowercasing, and whitespace collapse. Matching uses `simple`-configuration full-text search plus `pg_trgm` similarity and an exact normalized title match; ranking is computed in SQL on translations and original names with locale weights (`1.0` for translations in the requested locale, `0.7` for other translations; `1.0`/`0.7` for original titles depending on whether `original_language` matches the locale; fixed `0.8` for original person names) and a heavier weight for titles than overviews. Search uses OR token semantics. A query that normalizes to blank returns `200 {"items": [], "next_cursor": null}`. All query values are passed as bound parameters; `%`, `_`, backslashes, quotes, and punctuation are treated as data.
- `locale=fa|en` (default `fa`): controls localized fields, fallback order, and ranking weights. Search ranking considers translations in every locale (translations in the requested locale get full weight, others 0.7); display still follows the Phase 3 fallback chain and reports `localized_locale`.
- Browse/search filters (all optional): `kind=movie|tv_show` (`/search` and `/titles`; `/movies` and `/tv-shows` fix the kind), `genre=<slug-or-uuid>` (unknown identifiers produce an empty page), `year_from`/`year_to` (`1870–2100`, inclusive against `first_release_date`; undated titles are excluded when either bound is set; `year_from > year_to` returns `422 validation_error` with a `query.year_from` detail), `min_rating` (`0–10`, inclusive), `language=<2–10 letter code, case-insensitive>` (matches `titles.original_language`). Streaming-availability filtering is deferred to Phase 6, when `streaming_sources` exists.
- Search `sort`: `relevance` (default; score desc then id desc), `popularity`, `rating` (vote average desc, vote count desc), `release_date` (newest first, null dates last). Browse `sort`: `popularity` (default), `rating`, `release_date`. Unknown values fail validation (`422`).
- `limit=1..100` (default `20`) and `cursor` use opaque keyset cursors. Every cursor payload carries a context fingerprint (`f`) binding it to query normalization, locale, filters, kind, and sort; editing query/filter/sort/locale, reusing a cursor across endpoints, dropping `f`, or tampering returns `400 invalid_cursor`. Cursors remain stable when new rows are inserted after the first page. Search relevance cursors carry the rounded rank and id; browse cursors carry the sort key tuple and id.
- Search matching uses materialized match CTEs in PostgreSQL so the grouped text-scoring work runs once per request instead of being inlined and rescanned for every outer title/person row. A 60-request, six-shape p95 latency budget test with 408 titles passes under one second (`tests/integration/test_catalog_search.py`).

Example:

```bash
curl 'http://localhost:8080/api/v1/search?q=هوش%20مصنوعی&locale=fa&limit=20'
curl 'http://localhost:8080/api/v1/search?q=star&locale=en&year_from=2000&min_rating=7&sort=rating'
curl 'http://localhost:8080/api/v1/movies?genre=drama&language=en&sort=popularity&limit=10'
```

Phase 4 added no backend dependencies and no new tables; the development database was migrated to `0003_search_indexes` via `make migrate`. `/api/v1/search` and `/api/v1/search/people` return empty pages on a catalog without synced rows.

## Services

| Compose service | Image / build | Healthcheck | Notes |
| --- | --- | --- | --- |
| `postgres` | `infra/postgres/Dockerfile` (`postgres:17-bookworm` + init script) | `pg_isready` | Creates `moviehub_test` on first initialization; UTC |
| `redis` | `redis:7.4-alpine` | `redis-cli ping` | AOF everysec; internal only |
| `backend` | `backend/Dockerfile`, target `dev` | `/health/live` via Python `urllib` | Request-scoped DB/Redis clients; never runs migrations |
| `worker` | `backend/Dockerfile`, target `dev` | Celery `inspect ping` | `--pool=solo --concurrency=1`; `system.ping` and `catalog.sync_tmdb` tasks |
| `scheduler` | `backend/Dockerfile`, target `dev` | `/proc/1/cmdline` contains `celery.*beat` | Beat schedule empty so far |
| `frontend` | `frontend/Dockerfile`, target `dev` | internal `/api/health` on port 3000 | Next.js dev server |
| `nginx` | `infra/nginx/Dockerfile` (`nginx:1.30.9-alpine`) | `/nginx-health` | Publishes `${NGINX_PORT:-8080}:80`; resolves upstreams via Docker DNS |
| `migrate` (`tools` profile) | `backend/Dockerfile`, target `dev` | — | One-shot `alembic upgrade head`; includes revisions `0001_identity_audit`, `0002_catalog`, and `0003_search_indexes` |
| `e2e` (`tools` profile) | `frontend/Dockerfile.e2e` | — | Playwright 1.66.1 tool image with bundled browsers; not an application image |

PostgreSQL and Redis are not published to the host. Use `docker compose exec postgres psql -U moviehub -d moviehub` or a temporary port-forward if needed.

## Make targets

| Target | What it does |
| --- | --- |
| `make dev` | Runs `scripts/dev.sh`: validates Docker, creates `.env` if missing, `docker compose up --build --detach --wait`, checks `/health/ready`, prints URLs |
| `make down` | Stops and removes containers and the network; named data volumes are kept |
| `make logs` | Follows logs from all services |
| `make ps` | Shows all containers and health state |
| `make migrate` | Runs the one-shot Alembic service (`alembic upgrade head`, revisions `0001_identity_audit`, `0002_catalog`, `0003_search_indexes`) |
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
| `TMDB_API_KEY` | blank/commented | Optional server-side TMDB API key; needed only for live catalog sync. Blank means `not_configured` |
| `TMDB_BASE_URL`, `TMDB_IMAGE_BASE_URL` | `https://api.themoviedb.org/3`, `https://image.tmdb.org/t/p` | Validated http/https base URLs (no credentials/query/fragment) |
| `TMDB_TIMEOUT_SECONDS`, `TMDB_MAX_RETRIES`, `TMDB_RETRY_BACKOFF_SECONDS`, `TMDB_MIN_REQUEST_INTERVAL_SECONDS` | `10`, `3`, `0.5`, `0.05` (commented defaults) | Provider HTTP timeout, retry count for 429/5xx/network errors, exponential backoff base, minimum spacing between requests |
| `TMDB_SYNC_PAGES` | `1` (commented default) | Pages per TMDB list for `full` sync (1–20); `incremental` uses one page |
| `TELEGRAM_BOT_TOKEN` | commented out | Reserved for Phase 12; not loaded yet |

Compose supplies derived, non-secret application settings to containers: `APP_ENV=development`, `DATABASE_URL` (PostgreSQL logical database `moviehub`), `TEST_DATABASE_URL` (`moviehub_test`), `REDIS_URL` (`/0` cache/rate-limit state), `TEST_REDIS_URL` (`/15`), `CELERY_BROKER_URL` (`/1`), `CELERY_RESULT_BACKEND` (`/2`), the TMDB settings above, and `NO_PROXY` for internal hosts. Secrets are passed as individual environment entries, never by mounting `.env` or baking it into images.

No third-party API key is required to start the stack, run tests, or serve the catalog API; only live TMDB sync needs `TMDB_API_KEY`. Production mode enforces stronger guards (no docs, no wildcard hosts/CORS, explicit allowlists); see `backend/app/core/config.py` and its tests.

## Repository layout

```text
backend/                 FastAPI app, tests, Alembic config, Dockerfile
  app/
    main.py              application factory
    cli.py               server-side CLI (`promote-admin`, `sync-catalog`)
    core/                config, logging, middleware, errors, UTC helper
    api/                 health router and /api/v1 router mount
    db/                  declarative base/mixins, async session factory, engine, Redis client
    integrations/
      provider.py        normalized catalog provider dataclasses, protocol, errors
      tmdb/              HTTP client (rate limit/retries), payload mapping, TMDB provider adapter
    modules/
      auth/              security, cookies, rate limiting, sessions, dependencies, router
      users/             models, schemas, repository, service, router
      audit/             audit model and repository
      catalog/           models, schemas, pagination/cursors, search, repository, service, sync, router
    services/readiness.py  readiness probing
    worker/              Celery app, ping task, catalog sync task
  migrations/            Alembic environment + versions/0001_identity_audit.py, 0002_catalog.py, 0003_search_indexes.py
  tests/                 unit tests and integration/ real-stack tests (auth, users, catalog sync/API, catalog search, CLI, migrations)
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
.github/workflows/ci.yml GitHub Actions foundation job
docker-compose.yml, Makefile, .env.example
```

## Development workflow note: images bake the source

Compose deliberately has **no host bind mounts** for source code. On the development machine used for Phase 1 (macOS), Docker Desktop could not create bind mounts under `~/Desktop` (`mkdir /host_mnt/Users/.../Desktop: operation not permitted`), so the development images copy the source at build time. Consequences:

- There is **no live reload** for backend or frontend source edits. After editing code, run `make dev` (or `docker compose up --build -d <service>`) to rebuild and restart. `make check`, `make test`, and `make test-e2e` rebuild the relevant image before running.
- The database and Redis still use named volumes, so their data persists across rebuilds and `make down`.
- If you later reintroduce bind mounts on another host, verify Docker Desktop file-sharing permissions first; the Compose file and `.dockerignore` files are otherwise standard.

## Testing and quality gates

Run the stack first (`make dev` + `make migrate`), then:

```bash
make check       # backend: ruff format --check, ruff check, mypy; frontend: eslint, tsc
make test        # backend: pytest (unit + integration); frontend: vitest
make test-e2e    # Playwright smoke via Nginx from the e2e tool image
make verify      # HTTP + container health checks
```

- Backend tests (200 passing at the end of Phase 4: 154 unit + 46 real-stack integration) include:
  - Phase 1/2 coverage: settings validation, health/readiness, error envelopes/request IDs, password/JWT/cookie/CSRF, rate limits with hashed keys, profile/preferences, account deletion, audit privacy, admin CLI, `system.ping` round trip, and migration downgrade-to-base + upgrade-to-head.
  - Phase 3 unit coverage: TMDB HTTP client URL/header/query construction, retries/backoff/`Retry-After`/minimum interval, 404/401/403/malformed-body handling, sanitized errors, payload mapping (movie/TV normalization, translations, genre dedupe, credits filtering, official YouTube videos, season/episode fa merge and fallbacks), provider request paths/params, TMDB settings validation/bounds, and Celery task validation/dispatch.
  - Phase 3 integration coverage against real PostgreSQL `moviehub_test`: migration assertions for catalog tables/constraints/indexes; idempotent full/incremental/refresh sync with a deterministic fake provider (no duplicate titles, merge alias resolution, seasons/episodes, ratings, videos, error sanitization, partial/failed statuses, `already_running` guard); catalog API pagination across all pages, localization fallback values, kind-specific routes, alias/soft-delete handling, not-found/`invalid_cursor`/`validation_error` envelopes, and CLI missing-key behavior (`not_configured`, exit 1, no rows written).
  - Phase 4 unit coverage (`tests/test_catalog_search.py`): Persian/Arabic/diacritic/ZWNJ/tatweel/Latin normalization cases; deterministic, order-independent, context-sensitive cursor fingerprints; fingerprint rejection of missing/mismatched/uppercase/non-string values; strict cursor ISO date parsing and non-finite decimal rejection; cursor helper shape validation.
  - Phase 4 integration coverage (`tests/integration/test_catalog_search.py`) against real PostgreSQL `moviehub_test`: SQL-vs-Python normalization parity; relevance ranking with locale weights, exact-title boosts, overview-only matches and Persian searches; fallback localization; empty/blank/injection-like queries (`' OR 1=1; --`, `%`, `_`, `\`); filter combinations, inclusive boundaries, undated-title handling, sorts across full pages, and validation envelopes including custom year-range details; cursor fingerprint binding across sort/filter/kind/locale/query plus handcrafted/malformed cursor rejection; cursor stability under higher-ranked inserts for browse and search; exclusion of soft-deleted/merged titles and merged people; people search localization and cursor binding; public read-only authorization (no auth required, POST returns `405`); and a 60-request p95 latency budget over 408 seeded titles with materialized match CTEs.
- Frontend unit tests (12 passing) cover locale configuration and the readiness panel states (ready, degraded 503, unreachable, invalid payload, retry recovery) with mocked `fetch`. There are no frontend auth or catalog flows yet.
- E2E smoke tests (3 passing) load `/` → `/fa` redirect, Persian RTL, English LTR, live readiness through Nginx, and locale switching using Chromium from `mcr.microsoft.com/playwright:v1.66.1-noble`.
- Production targets build locally with `make build-prod`; they run as non-root `app` (uid 1001). Production TLS/deployment is Phase 13.

The GitHub Actions workflow `.github/workflows/ci.yml` runs the same targets on `ubuntu-latest` for pushes to `main` and pull requests. Confirmed remote runs: Phase 1 `main` [run 52249304563](https://github.com/D-A-R-93/MovieHub/actions/runs/52249304563), Phase 2 commit `8928e1d` [run 52260440042](https://github.com/D-A-R-93/MovieHub/actions/runs/52260440042), and Phase 3 commit `f3e18b6` [run 52280070874](https://github.com/D-A-R-93/MovieHub/actions/runs/52280070874) all passed. Phase 4 changes were verified locally and are not committed/pushed yet, so no Phase 4 remote CI run exists.

## Troubleshooting

| Symptom | Cause / fix |
| --- | --- |
| `The Docker daemon is not reachable` | Start Docker Desktop / the Docker service and confirm `docker info` succeeds. |
| Image pulls fail with Docker Hub token timeouts | Transient registry/network issue; re-run `make dev`. |
| First `make test-e2e` takes a long time | It pulls the multi-GB Playwright base image from MCR; later runs use the cached image. The build avoids Playwright's separate browser CDN, whose downloads can be geo-blocked. |
| Port 8080 already in use | Set `NGINX_PORT` in `.env` (e.g. `8090`), run `make dev`, and use `http://localhost:8090` (or `BASE_URL=http://localhost:8090 make verify`). |
| `/health/ready` returns 503 while `/health/live` returns 200 | Expected when PostgreSQL or Redis is deliberately stopped or still starting. Check `docker compose ps`, `make logs`, and dependency health; backend stays up because its Compose healthcheck uses liveness. The response names only which component is `unavailable`. |
| Catalog API returns empty pages after `make migrate` | Expected without a completed sync: no seed/fake catalog data is shipped. Configure `TMDB_API_KEY`, recreate backend/worker so they see it, then run `sync-catalog`. |
| `sync-catalog` exits 1 with "not configured" | `TMDB_API_KEY` is missing/blank or the container was not recreated after editing `.env`. Set it server-side and run `docker compose up -d --force-recreate backend worker scheduler`. |
| Code edits do not appear | Dev images bake source (see above); run `make dev` or rebuild the service. |
| Need a completely clean local state | `docker compose --profile tools down -v` **deletes the local PostgreSQL and Redis volumes**. Not run during Phase 3/4 verification; run it only when a reset is intended. |
| Tests fail with a database/Redis guard error | Tests only connect to `*_test` databases and Redis DB 15. Check `.env` and `TEST_DATABASE_URL` / `TEST_REDIS_URL` rather than pointing tests at dev data. |
| `make down` then `make dev` loses nothing | `make down` keeps named volumes. Only `down -v` removes data. |

## Known limitations in Phases 0–4

- Catalog/search frontend pages, streaming availability/player, watchlists/history, recommendations, social features, Watch Party, admin UI, and Telegram are not implemented yet. `user_favorites`/favorite-genre/person tables exist from revision `0002_catalog`, but their personalization APIs arrive later. Search/filter discovery exists as backend API endpoints only.
- No frontend auth/account or catalog/search screens yet; Phase 2–4 APIs are JSON endpoints exercised by backend tests and curl. The `/fa` and `/en` pages remain the temporary infrastructure status shell until Phase 5.
- Phase 4 search uses PostgreSQL full-text/trigram indexes with `simple` configuration and an immutable SQL normalizer mirrored in Python; ranking is lexical plus trigram similarity, with no stemming, synonyms, keywords/moods, or separate search engine. The p95 query budget is measured on a deterministic 408-title seed fixture (not a production-scale corpus); query matching uses OR token semantics across `websearch_to_tsquery` output. There is no shared Redis cache for catalog/search pages beyond the existing 60-second HTTP `Cache-Control` header.
- Streaming-availability filtering is deferred to Phase 6, when `streaming_sources` and provider integrations exist. People search covers names only (no biography search), and standalone person biographies/translations are still not synced from TMDB.
- Phase 3 catalog sync covers TMDB only and syncs movie/TV metadata, genres, credits, official YouTube video references, and seasons/episodes. It does not ingest TMDB person biographies/translations (people are created from credits and can carry manual translations), episode-level credits, keywords, images beyond stored poster/backdrop/profile paths, or streaming availability. Streaming availability is a later phase and default-denied.
- Live TMDB network calls were not exercised in automated verification because no real API key is configured; the adapter is tested with deterministic fixtures and the HTTP client with unit tests. Error messages are sanitized (no API key or provider payload dumps).
- TMDB terms/attribution must remain visible wherever TMDB data is displayed once product UI exists; the current frontend has no catalog UI.
- Refresh tokens are opaque per-session credentials (not classic JWT refresh tokens); this is intentional so reuse detection and server-side revocation are authoritative.
- Local environment is HTTP only on `localhost:8080`, so cookies are not `Secure` locally (they are `Secure` when `APP_ENV=production`); TLS/HSTS and production deployment hardening are Phase 13.
- No email verification, password-reset, OAuth, or Telegram identity flows yet (email verification field exists; OAuth/Telegram arrive in later phases).
- No live reload in local Compose because source is baked into images (macOS Desktop bind-mount restriction).
- Celery worker is intentionally single-concurrency; beat has no schedule yet. Catalog sync is currently triggered manually via CLI/Celery task.
- Tooling warnings accepted so far: ESLint 9 emits an upstream deprecation warning (ESLint 10 is not yet compatible with `eslint-config-next` plugin peers); Starlette's `TestClient` emits a deprecation warning about `httpx` (migrating to `httpx2` requires an explicit dependency decision).
- Postgres/Redis are internal-only; there is no published port for GUI clients by default.

## Phase 5 starting point

Phase 5 replaces the temporary Phase 1 status shell with the real bilingual design system and product pages. Use the Phase 3/4 catalog and discovery APIs (`/api/v1/titles`, `/search`, `/search/people`) for catalog/search UI, keep TMDB attribution visible wherever TMDB data appears, and do not present fake catalog rows as real data. Streaming availability and playback UI remain Phase 6 work; add the availability filter once Phase 6 has an authorized provider integration. Catalog/search APIs are already verified with backend tests; no frontend catalog/search pages exist yet.
