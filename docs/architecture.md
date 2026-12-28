# MovieHub Architecture

Status: **Phases 0–3 implemented** (Phase 1 completed 2026-12-27; Phase 2 and Phase 3 completed 2026-12-28). This document describes both the implementation that exists today and the target architecture that later phases must follow. Sections about later domain features are designs, not claims that those features are implemented.

## 1. Goals and constraints

MovieHub is a Persian-first (RTL), bilingual (Persian/English, LTR) movie and TV discovery, personalization, and social platform. The foundation is built so that later phases can add catalog, streaming guidance, watch parties, personalization, social features, an admin panel, and a Telegram Mini App/bot without splitting into microservices prematurely.

Non-negotiable constraints:

- **Modular monolith first.** One deployable FastAPI application, one asynchronous worker process, one scheduler, and one Next.js application. Modules have explicit boundaries so a future extraction is possible, but no service is extracted without demonstrated need.
- **One browser origin.** Nginx publishes a single origin (`http://localhost:8080` locally). It sends `/api/` and `/health/` to FastAPI and every other path to Next.js. Browser code uses relative URLs only. This keeps cookies same-origin and makes the same frontend usable as a Telegram Mini App.
- **PostgreSQL is the source of truth.** Redis holds cache entries, rate limits, Celery broker/result data, and ephemeral real-time state. Redis is never the only home of durable data.
- **Rights-aware by design.** Metadata provider APIs do not grant streaming or redistribution rights. The product links to providers and plays only through integrations that are permitted to do so. There is no scraping of unauthorized streaming sites, no DRM circumvention, no re-encoding or redistribution of protected video, and no claim that availability implies a right to watch or to host a watch party.
- **Secrets stay server-side.** Provider credentials, bot tokens, signing keys, and database passwords live only in server environment variables or a secret manager. They are never committed, shipped to the browser, written to logs, or stored in the database. No third-party credential is required to start the stack or run tests; Phase 3 uses an optional server-side `TMDB_API_KEY` for live catalog sync only, and the Telegram bot token remains reserved for Phase 12.

## 2. System context

```mermaid
flowchart LR
    Browser["Browser / Telegram Mini App\n(Persian RTL default, English LTR)"]
    Nginx["Nginx :8080\nsingle public origin"]
    Next["Next.js 16 App Router\nUI, SSR, BFF routes"]
    API["FastAPI\nmodular monolith"]
    Worker["Celery worker + beat\nbackground jobs"]
    PG[("PostgreSQL 17")]
    Redis[("Redis 7.4\nlogical DBs 0/1/2/15")]
    Providers["External metadata providers\n(TMDB in Phase 3; others later)\nserver-side adapters only"]

    Browser -->|HTTP + WebSocket| Nginx
    Nginx -->|"/api/*, /health/*"| API
    Nginx -->|"everything else"| Next
    Next -->|"/health/ready via proxy"| Nginx
    API --> PG
    API --> Redis
    Worker --> PG
    Worker <--> Redis
    API -.->|"server-side, adapter boundary"| Providers
    Worker -.->|"sync jobs"| Providers
```

The browser never talks to PostgreSQL, Redis, FastAPI's internal port, or external provider APIs directly. In production, only Nginx (or an upstream load balancer terminating TLS in front of it) is exposed. Local Compose follows the same rule: only Nginx publishes a host port.

## 3. Repository layout

```text
backend/
  app/
    main.py              # create_app() factory + lifespan
    cli.py               # operator commands (promote-admin, sync-catalog)
    core/                # settings, structured logging, errors, middleware
    db/                  # declarative base/mixins, async engine/session, registry
    api/                 # health router, dependencies, versioned API router
    integrations/
      provider.py        # normalized provider dataclasses/protocol/errors
      tmdb/              # HTTP client, payload mapping, TMDB provider adapter
    modules/
      auth/              # password/JWT/cookies/CSRF/rate-limit, login/refresh/logout
      users/             # profile, preferences, account deletion
      audit/             # append-only audit log model/repository
      catalog/           # catalog models, sync, read API, cursor pagination/localization
    services/            # cross-cutting application services (readiness)
    worker/              # Celery app and tasks (system.ping, catalog.sync_tmdb)
  migrations/            # Alembic environment + revisions 0001_identity_audit, 0002_catalog
  tests/                 # unit tests + integration tests (real PG/Redis/Celery)
frontend/
  src/app/[locale]/      # root layout + temporary foundation status page
  src/app/api/health/    # internal container liveness route
  src/components/        # providers, readiness panel, shadcn/ui primitives
  src/i18n/              # locale configuration and direction helpers
  src/messages/          # fa.json, en.json
  src/lib/               # shared utilities
  e2e/                   # Playwright smoke tests through Nginx
infra/
  nginx/                 # reverse proxy image and configuration
  postgres/              # Postgres image with the test-database init script
docs/                    # architecture, roadmap, database design
scripts/                 # dev.sh (bootstrap/start), verify.sh (HTTP/service checks)
```

### Domain module convention

Empty domain-module scaffolds are not created ahead of their phase; Phase 2 created `auth`, `users`, and `audit`, and Phase 3 created `catalog`. Each domain module arrives in its phase inside `backend/app/modules/<name>/` (or an equivalent flat package if the module is tiny) with the same internal shape:

```text
modules/<domain>/
  router.py        # FastAPI routes, dependencies, API schemas
  schemas.py       # Pydantic request/response models (never ORM objects)
  service.py       # business rules, authorization, transactions
  repository.py    # SQLAlchemy queries only
  models.py        # SQLAlchemy ORM models
```

Rules:

- `router → service → repository → models`. Routers do not contain SQL; repositories do not contain business policy; models do not import FastAPI.
- Cross-module calls go through the other module's public service interface, not its repository or private helpers.
- External integrations live behind adapters in `app/integrations/<provider>/` and are injected into services. Adapters own HTTP calls, retries, timeouts, response normalization, and provider-specific rate limits.
- Shared infrastructure (`core`, `db`, logging, error handling) is imported by modules; modules are never imported by `core` or `db`.
- Worker tasks call the same service functions as the API. They must create and dispose their own database engine/session inside the task; API and worker processes never share an engine or event loop.

Implemented modules: `auth`, `users`, `audit` (Phase 2) and `catalog` (Phase 3, with movie/TV title, season/episode, genre, person/credit, external-rating, and video read boundaries inside it). Planned modules (by roadmap phase, not created yet): `search`, `providers`/`streaming`, `subtitles`, `watch_history`, `watchlist`, `collections`, `ratings`, `reviews`, `recommendations`, `watch_party`, `notifications`, `subscriptions`, `analytics`, `admin`. Very small related concerns may share a package, but ownership of tables and services stays explicit.

## 4. Current runtime topology

| Service | Role | Healthcheck (purpose) |
| --- | --- | --- |
| `postgres` | Primary database; creates the isolated `moviehub_test` database on first init | `pg_isready` |
| `redis` | Cache, broker, result backend, future real-time state; AOF enabled | `redis-cli ping` |
| `backend` | FastAPI via Uvicorn (`app.main:create_app --factory`) | HTTP `GET /health/live` — liveness only, dependency-free |
| `worker` | Celery worker, single concurrency, `solo` pool in Phase 1 | `celery inspect ping` to that container's node |
| `scheduler` | Celery beat; no schedule entries yet (catalog sync is currently on-demand via CLI/task) | PID 1 command line contains `celery ... beat` |
| `frontend` | Next.js dev server in Compose; standalone server in the production target | internal `GET /api/health` on port 3000 |
| `nginx` | Public origin and reverse proxy | internal `/nginx-health` |
| `migrate` (profile `tools`) | One-shot `alembic upgrade head`; never run by the API entrypoint | none |
| `e2e` (profile `tools`) | Playwright tool container, never part of application images | none |

Readiness (`/health/ready`) is deliberately **not** the container healthcheck. A temporary Postgres or Redis outage must show up as `503 not_ready` and a degraded UI without Docker restarting healthy API containers in a loop. The API starts without connecting to dependencies at import time; the lifespan creates lazy client objects and readiness opens short-timeout probes.

Local Compose runs source that is copied into the development images rather than bind-mounted from the host. This keeps the stack runnable on hosts where Docker Desktop cannot share folders under macOS privacy controls (observed for `~/Desktop` during Phase 1). Re-run `make dev` (or `make check`/`make test`, which rebuild their tool images) after editing source. Dependencies, bytecode caches, Playwright browsers, and Postgres/Redis state remain inside images or named volumes.

## 5. Request lifecycle (implemented foundation)

1. A request reaches Nginx. `/api/...` and `/health/...` are proxied to FastAPI using a Docker-DNS resolver with a variable upstream, so recreating a container does not leave a stale IP. All other paths go to Next.js. WebSocket upgrade headers and a `Connection` map are configured for later HMR/watch parties.
2. FastAPI's outermost `RequestContextMiddleware` validates or replaces `X-Request-ID` (safe characters only), stores it on request state, binds it into structured log context, adds it to the response, and logs a summary with method, path, status, and duration. Query strings and bodies are not logged.
3. `AllowedHostsMiddleware` rejects unlisted `Host` headers with a JSON error envelope. Production settings reject an empty allowlist or `*`.
4. CORS is explicit-allowlist only and refuses `*` in every environment. Credentials are enabled for the configured origins because the future auth flow uses secure cookies.
5. Routing reaches health endpoints or `/api/v1/...`. The versioned router currently mounts the Phase 2 auth routes (`/api/v1/auth/{register,login,refresh,logout}`), user routes (`/api/v1/users/me`, `/api/v1/users/me/profile`, `/api/v1/users/me/preferences`, `DELETE /api/v1/users/me`), and the Phase 3 public catalog routes (`/api/v1/{titles,movies,tv-shows,seasons,episodes,genres,people}`).
6. Errors use one envelope:

```json
{
  "error": {
    "code": "not_found",
    "message": "Not Found",
    "request_id": "..."
  }
}
```

Validation errors add a `details` list containing only location, message, and type — never the raw rejected input. Unexpected exceptions are logged server-side with traceback but return a sanitized `500 internal_error`; stack traces and exception text never reach clients.

### Health contract

- `GET /health/live` → `200 {"status":"ok"}`. No database, Redis, or network access. Always `Cache-Control: no-store`.
- `GET /health/ready` → probes database (`SELECT 1`) and Redis (`PING`) concurrently with a short timeout.
  - Ready: `200 {"status":"ready","checks":{"database":"ok","redis":"ok"}}`
  - Not ready: `503 {"status":"not_ready","checks":{"database":"unavailable","redis":"ok"}}` (or either/both unavailable)
  - Logs record component name and error/timeout class only; connection strings and exception messages are never logged by the probe.
- In production (`APP_ENV=production`) Swagger UI, ReDoc, and the OpenAPI schema are disabled. Outside production they are at `/api/docs`, `/api/redoc` (disabled), and `/api/openapi.json`.

## 6. API conventions

- Versioned prefix `/api/v1`; health endpoints live outside the versioned prefix because orchestrators probe them.
- JSON request and response bodies; UTC ISO-8601 timestamps; UUID identifiers serialized as strings.
- Collections use cursor pagination (`limit` plus an opaque `cursor`) with stable ordering; response metadata carries the next cursor. Offset pagination is avoided for large tables. Implemented in Phase 3: cursors are opaque base64url JSON payloads bound to each endpoint's keyset sort key (`limit` 1–100, default 20), malformed/cross-endpoint cursors return `400 invalid_cursor`, and catalog responses use `Cache-Control: public, max-age=60` while error envelopes default to `no-store`.
- Input validation with Pydantic schemas; authorization and object-level checks in services; 404 is returned instead of 403 when revealing existence would leak private resources.
- API schemas are separate from ORM models. Database columns are never returned automatically.
- OpenAPI in non-production is generated from the app; CI checks type-safety and tests, not a hand-maintained schema copy.
- Error envelope and request-ID behavior above apply to every route, including future modules.

## 7. Identity and authentication (Phase 2 implemented; Phase 12 extends)

Implemented in Phase 2 (`backend/app/modules/{auth,users,audit}`, revision `0001_identity_audit`):

- **Web login/registration:** username or email plus password. Passwords are hashed with **Argon2id** (`argon2-cffi`, never reversible encryption); a dummy verification path equalizes timing for unknown users on login. OAuth/Telegram identities will attach to `user_identities` in later phases; `user_identities` exists but no external provider login is wired yet.
- **Sessions and tokens:** short-lived access JWT (HS256, issuer `moviehub`, audience `moviehub-api`, required `iss/aud/sub/sid/type/iat/exp`; default TTL 900s) plus a rotating opaque refresh token (default TTL 30 days). Only a SHA-256 hex hash of the refresh token is stored in `auth_sessions`. Each access token is bound to a session id; every authenticated request verifies the session still exists, belongs to the user, is unrevoked, and is unexpired. Refresh rotation revokes the old token (`revoked_reason='rotated'`); reuse of an already-revoked token revokes all active sessions for the user (`revoked_reason='reuse_detected'`) and writes an `auth.refresh_reuse_detected` audit row. Expired refresh tokens are rejected without revoking.
- **Cookies and CSRF:** browser cookies are `mh_access` (`HttpOnly`, path `/`), `mh_refresh` (`HttpOnly`, path `/api/v1/auth`), and `mh_csrf` (readable by JS, path `/`); all are `SameSite=Lax` and `Secure` only when `APP_ENV=production`. Cookie-authenticated mutations require `X-CSRF-Token` matching `mh_csrf` (constant-time comparison) on register/login/refresh/logout and profile/preferences/delete mutations. Bearer (`Authorization: Bearer <jwt>`) requests skip CSRF; a present but malformed Authorization header never falls back to cookies. Auth failures return a `401 unauthorized` envelope with `WWW-Authenticate: Bearer`.
- **Rate limiting:** Redis DB 0 fixed-window atomic counters for `register`, `login-ip`, `login-identifier`, and `refresh` (defaults 5/3600s, 10/900s per IP and identifier, 60/300s; configurable via `AUTH_*` settings). Redis keys contain only `HMAC-SHA-256(JWT_SECRET, "ratelimit:{scope}:{subject}")` suffixes — never raw IPs, usernames, or emails. Exceeded limits return `429 rate_limited` with `Retry-After`.
- **Admin/RBAC:** roles (`user`, `moderator`, `admin`) are stored on `users` and enforced in services, never by client-side route hiding. Bootstrap the first admin with `python -m app.cli promote-admin <username-or-email>` (idempotent for existing admins; rejects missing or inactive users) which audits `admin.bootstrap_promoted`. Dedicated admin endpoints belong to Phase 11.
- **Audit and privacy:** `audit_logs` records register, login, failed login, logout, refresh reuse, account deletion, and admin bootstrap events with request id and `ip_hash = HMAC-SHA-256(JWT_SECRET, "ip:{raw_ip}")`. Raw IP addresses are never stored; session rows store the same hash. Passwords, tokens, and raw identifiers are never written to audits or logs.
- **Account deletion:** `DELETE /api/v1/users/me` requires the current password (CSRF for cookie auth), revokes all sessions (`account_deleted`), anonymizes the user row (status `deleted`, deleted timestamp, randomized username, cleared email/password/verification), scrubs identities, neutralizes profile/preferences, and audits `user.account_deleted` with the session count. The original username/email become available for re-registration.
- **Future (Phase 12):** Telegram Mini App login will receive `initData`, validate its HMAC signature with the bot token server-side, check `auth_date` freshness, and reject unsigned/replayed payloads. Client-supplied `user.id`, username, or profile fields remain untrusted input until that validation succeeds. The bot token is server-only. Optional OAuth identities follow the same `user_identities` model.

## 8. Content rights, providers, and streaming (Phase 3 metadata implemented; Phases 6 and 9 for streaming/watch party)

- **Implemented in Phase 3:** metadata (titles, credits, artwork URLs, official video references) enters only through the server-side `CatalogProvider` adapter; `app/integrations/tmdb/` is the only code that talks to TMDB, reads `TMDB_API_KEY` from server settings, enforces timeout/retry/rate pacing, normalizes payloads, and records sanitized errors. Only TMDB metadata, image URLs, IMDb IDs, official YouTube video keys (official trailers/clips), and air/release dates are stored — never video files or unofficial/unauthorized video links. TMDB attribution ("This product uses the TMDB API but is not endorsed or certified by TMDB") is documented and must be shown wherever TMDB data is displayed in product UI. A missing key yields a clean `not_configured` result with no synthetic catalog rows.
- Metadata (titles, credits, artwork URLs, availability links) may come only from configured providers under their terms, with attribution. Provider credentials remain in server environment/secret storage and are read by server-side adapters only.
- `streaming_providers` records integration type and policy flags such as `watch_party_allowed`. A provider adapter is the only code allowed to call that provider's API. Adding or enabling a provider requires a configured, authorized integration; no placeholder playback is shown as working.
- `streaming_sources` stores availability regions, offer types, quality, and deep links. Links are opened at the provider; MovieHub does not embed, proxy, re-encode, download, or redistribute protected video unless a specific provider agreement explicitly permits it.
- Subtitles come only from licensed/provider-authorized sources or user uploads that pass rights acceptance and moderation.
- A Watch Party is rejected unless the selected title/source has a configured provider policy that permits shared watching. The product still does not transmit video: it synchronizes controls among participants while playback happens through the permitted provider's own player/embed. This check is enforced server-side when creating or changing a room and re-checked on join.
- External metadata videos are links to official trailers/clips; they are not treated as permission to stream full titles.

## 9. Data and caching strategy

PostgreSQL schema details live in [database.md](database.md). Key architectural points:

- `titles` is a supertype with 1:1 `movies` and `tv_shows` subtypes. Translations are normalized tables keyed by `(entity_id, locale)`. All catalog-linked user data references `title_id`; there are no polymorphic movie-or-show foreign keys. Episode-aware tables (`watch_history`, `streaming_sources`, `subtitles`, `watch_parties`, `notifications`) carry an optional `episode_id`.
- Duplicate catalog entries are prevented by unique provider external IDs, unique slugs, and a merge pointer reviewed by the catalog service. Ratings/reviews/watchlists/collections/favorites/subscriptions are title-level in the base schema; episode-level ratings/reviews are explicitly deferred.
- Redis logical database allocation:

| DB | Purpose |
| --- | --- |
| 0 | Application cache, rate limits, ephemeral sessions/state |
| 1 | Celery broker |
| 2 | Celery result backend |
| 15 | Integration tests only |

- Cache keys are namespaced and versioned (`mh:v1:<domain>:<purpose>:...`). Private data is always scoped by user id; authorization checks happen before cache lookup, never after. Writes invalidate affected keys after the database transaction commits. Cache entries always have TTLs; a cache miss must be safe.
- Pagination uses keyset cursors over indexed columns, not deep offsets. Large tables (notifications, activity, audit logs) will be partitioned or retention-pruned when volume requires it. Phase 3 implements this for the public catalog read API with 60-second public cache headers; there is no shared Redis cache layer for catalog pages yet (to be added only when measured).
- Catalog sync writes (`catalog_sync_runs`, idempotent title upserts) happen in an explicit one-shot CLI call or Celery worker task, not on the API request path (public catalog routes are read-only).

## 10. Catalog, search, and localization (Phase 3 implemented; Phases 4–5 extend)

Implemented in Phase 3 (revision `0002_catalog`, `app/modules/catalog/`, `app/integrations/{provider.py,tmdb/}`):

- **Schema:** `titles` supertype + 1:1 `movies`/`tv_shows` subtypes, normalized translation tables (`title_translations`, `genre_translations`, `person_translations`, `season_translations`, `episode_translations`), `genres`/`title_genres`, `people`/`credits`, `seasons`/`episodes`, `title_external_ids`, `title_external_ratings`, `title_videos`, `catalog_sync_runs`, plus title-level favorite link tables (`user_favorites`, `user_favorite_genres`, `user_favorite_people`; APIs later). Merge pointers (`merged_into_title_id`, `merged_into_person_id`) resolve aliases to canonical rows; soft-deleted rows are excluded from listing and lookup.
- **Provider boundary and sync:** a normalized `CatalogProvider` interface with typed provider errors isolates TMDB. `TmdbHttpClient` (stdlib `urllib.request`, injectable opener/sleep/monotonic) enforces timeout, minimum request interval, retries on 429/5xx/network errors with exponential backoff or capped numeric `Retry-After`, maps 404 to `ProviderNotFoundError`, and returns sanitized errors that never include credentials, URLs, or provider payload dumps. Mapping normalizes movie/TV statuses, en/fa/original translations (filtered to wanted locales), genres, cast/crew (filtered/deduped), TV creators, official YouTube videos, images/IMDb IDs, and seasons/episodes (fa payload merged with English; English fallback if fa fetch fails).
- **Sync jobs:** `CatalogSyncService` supports `full` (popular + top-rated lists up to `TMDB_SYNC_PAGES` pages), `incremental` (one page of popular movies/TV), and `refresh` (stored external IDs only). Upserts are idempotent per `(provider, media_type, external_id)`, create stable slugs, resolve existing merged aliases to canonical titles, update existing rows without duplicates, record `items_processed/created/updated/skipped/failed`, and finish as `succeeded`/`partial`/`failed` with sanitized `error_summary`. A partial unique index prevents two concurrent runs for the same `(provider, job_type)`. A missing key returns `not_configured` and writes nothing. CLI `sync-catalog` and Celery task `catalog.sync_tmdb` call the same service; beat scheduling remains intentionally empty.
- **Localized read API:** public routes under `/api/v1` for titles, movies, TV shows, seasons, episodes, genres, people/credits, external ratings, and videos; identifier lookup by UUID or slug follows merged aliases; kind-specific detail routes 404 on kind mismatch. Localized fields resolve in the documented fallback order: requested locale → original language when a translation exists → English → Persian → any available translation (sorted) → original source title/label. Each localized response reports `localized_locale`; sync does not synthesize original-language translation rows. Lists use opaque keyset cursor pagination per endpoint sort key; `AppError` envelopes cover `404 not_found`, `400 invalid_cursor`, and `422 validation_error`.
- **Attribution/rights:** External ratings store source URLs and IMDb IDs come from provider external IDs; only official YouTube trailers/clips are stored as video references; no media is proxied or redistributed.

Still planned:

- **Search (Phase 4):** PostgreSQL full-text search and trigram indexes on localized names/overviews, plus filtered browsing by genre, year, rating, provider availability, and language; ranking, Persian/Arabic normalization, cursor stability, and measured query budgets. A search engine is not added until PostgreSQL limits are measured.
- **Frontend (Phase 5):** `/fa` is the default locale and `/en` is English; the root path redirects to `/fa`. Document language and direction are set on `<html>` (`lang="fa" dir="rtl"` / `lang="en" dir="ltr"`). Layout uses CSS logical properties so components mirror correctly. Phase 5 builds the real design system and catalog/discovery pages (with TMDB attribution) and removes/folds the temporary Phase 1 status shell; there is no catalog UI yet.

## 11. Personalization and Mood Cinema (Phase 8)

- A transparent scoring engine combines explicit favorites (genres, people), ratings, watch history completion, watchlist intent, and catalog similarity signals. Scores and human-readable explanations are stored in versioned recommendation caches with expiration.
- Recommendation logic is a pure, testable domain service with an algorithm version. It is modular so a later ML/LLM ranker can replace or re-rank without changing APIs.
- Mood Cinema maps a curated set of moods (relaxing, emotional, mind-bending, surreal, dark, funny, adventurous, romantic, cosmic, nature-focused) to title tags and metadata. Natural-language mood requests use a lightweight parser/adapter; if an LLM adapter is ever enabled, it is optional, server-side, keyed by server env vars, rate-limited, and never required for baseline recommendations. Every result includes an explanation grounded in available metadata.

## 12. Watch Party real-time design (Phase 9)

- A dedicated WebSocket endpoint is served by FastAPI and reached through Nginx's upgrade proxy on the same origin. Authentication uses the normal session; each connection is authorized for the room and playback source.
- **Durable state** (room, host, membership, persisted chat/reaction messages, final status) lives in PostgreSQL. **Ephemeral state** (presence, playback status, playhead position, server receipt time, sequence number, room expiry timers) lives in Redis with TTL and is published to room members through Redis pub/sub (or streams) so multiple API workers can serve one room.
- Sync protocol: host actions carry a monotonically increasing room revision. Clients correct drift using server time plus measured latency; late joiners receive a snapshot of `{status, position, revision, server_time, provider_source}`. Host transfer is a transactional membership change plus a new revision. Reconnects resume from the last acknowledged revision and snapshot.
- Expired/ended rooms stop accepting joins; ephemeral keys expire automatically. Chat rate limiting and message size limits are enforced server-side.
- Server-side policy rejects rooms or source changes where the provider is not marked permitted for watch parties. No video is proxied through MovieHub.

## 13. Telegram integration (Phase 12)

- The Telegram bot uses webhook updates, validates Telegram's secret-token header, and talks to services through the same application layer as the API; bot handlers contain no business logic.
- Telegram Mini App opens the same Nginx origin. `initData` is validated server-side on every login/session exchange; Mini App user fields are display hints only until verified. Telegram user ids map through `user_identities` (`provider='telegram'`), never via a separate shadow account system.
- Notifications can target Telegram through the notifications module and per-channel preferences. Rate limits and opt-in/opt-out rules apply. Bot tokens and webhook secrets are server-only and never enter frontend bundles, API responses, or logs.

## 14. Observability and operations

- **Logging:** structlog JSON to stdout for API and worker, with timestamps, level, event name, request ID, and bound context. Access summaries include method/path/status/duration. Passwords, tokens, Telegram `initData`, cookie/authorization headers, provider credentials, and request bodies are never logged. Uvicorn and Celery loggers propagate through the same formatter.
- **Request correlation:** `X-Request-ID` is accepted only if it matches a safe pattern, otherwise generated; it is returned on every response and carried into error envelopes and logs. Future background tasks should record request/correlation IDs in task metadata where practical.
- **Audit:** `audit_logs` (append-only, separate from the future user-facing activity feed) records auth and destructive account events plus admin bootstrap/role changes with request id and hashed IP; moderation actions arrive with Phase 10/11.
- **Health and probes:** as in section 4. Liveness never depends on external services; readiness reflects dependencies with bounded timeouts.
- **Local operations:** structured logs from every container go to stdout (`make logs`); `make ps` shows health; `make verify` asserts endpoints and service health. No raw `.env` mounting into containers.

## 15. Testing architecture

- **Backend unit/API:** pytest; settings validation, middleware, error envelopes, health readiness states with injected fakes, Celery task tests, password/JWT/cookie/CSRF helpers, request schema validation, TMDB HTTP client retry/backoff/rate-limit sanitization, TMDB payload mapping/season merging with fixture payloads, and provider path/params validation. Tests never require network services unless marked `integration`; no test calls the live TMDB API.
- **Backend integration:** run inside the Compose network against real PostgreSQL and real Redis (`moviehub_test` and Redis DB 15); Celery task tests use in-process dispatch/deterministic fakes and the Phase 1 stack test covers a live `system.ping` round trip. `TEST_DATABASE_URL` must target a database ending in `_test` (created by the Postgres entrypoint init script), Redis test URL must use DB 15; tests refuse to run otherwise. Unit tests use safe placeholder env vars from `conftest.py`. Integration coverage includes Alembic upgrade/downgrade/upgrade through `0002_catalog`, catalog sync with a deterministic fake provider (idempotency, merge alias resolution, seasons/episodes, error statuses, `already_running`, missing-key CLI), Phase 3 catalog API contract tests (cursor pagination, localization fallback, aliases/soft delete, error envelopes/cache headers), plus the Phase 2 auth/user/rate-limit/audit coverage.
- **Frontend unit:** Vitest + Testing Library + jsdom with mocked `fetch`; validates i18n direction, readiness view states (ready, degraded, unreachable, invalid payload, retry), and component rendering.
- **End-to-end:** Playwright smoke tests run through Nginx in a dedicated `mcr.microsoft.com/playwright:v1.66.1-noble` tool container, never inside app images. Tests assert `/fa` RTL, `/en` LTR, default redirect, live readiness indicator, and the API readiness response.
- **Quality gates:** Ruff format/lint, mypy strict for Python; ESLint and TypeScript strict for frontend. CI calls the same Make targets verified locally.

## 16. Key decisions and trade-offs

| Decision | Rationale |
| --- | --- |
| Modular monolith with phased domain modules | Avoids distributed-system cost and empty scaffolding while preserving boundaries. |
| Single Nginx origin | Same-origin cookies/CSRF simplification, one URL for web and Telegram Mini App, hides internal services. |
| `titles` supertype + `movies`/`tv_shows` subtypes | One foreign key target for ratings, reviews, watchlists, history, and notifications; avoids polymorphic joins. |
| Normalized translation tables | Indexable localized search and clean fallback order. |
| Alembic never run by API entrypoint | Multiple replicas cannot race migrations; schema changes are explicit one-shot operations. |
| Readiness not used as container healthcheck | Prevents restart cascades during dependency outages. |
| `subscriptions` means title follow for notifications | No billing requirement exists; payments are explicitly out of scope. |
| Title-level ratings/reviews in base schema | Matches phase scope; episode-level support remains an explicit extension point documented in the DB design. |
| PostgreSQL/Redis not published in local Compose | Reduces exposed surface; `docker compose exec` covers debugging. |
| Container-internal dependencies only; no browser use of `postgres`, `redis`, `backend` hostnames | Browser requests always go through Nginx; server-only code uses internal URLs with `NO_PROXY` set. |
| Compose development images copy source instead of bind-mounting | Runs reliably even when Docker Desktop lacks macOS permission to share `~/Desktop`; deterministic rebuilds. |
| Image-baked browser tests using Playwright's official image | Avoids external browser CDN downloads (blocked in some networks) and keeps app images small. |
| Argon2id + rotating opaque refresh token with hashed storage | Industry-standard password hashing; stolen DB dump does not yield usable refresh tokens; reuse detection limits session-theft damage. |
| Access JWT bound to server-side session row | Revocation/logout takes effect immediately instead of waiting for JWT expiry. |
| CSRF double-submit cookie for cookie auth; Bearer skips CSRF | Browser cookies need CSRF protection; API/mobile clients using Bearer headers are not vulnerable to browser CSRF. |
| Rate-limit keys are HMAC digests in Redis | Abuse controls work without persisting raw IPs or account identifiers in Redis. |
| Temporary Phase 1 UI | Proves bilingual direction and readiness without pretending product design/catalog is finished; Phase 5 owns product design. |
| TMDB adapter behind a normalized provider interface, HTTP via stdlib `urllib.request` | Keeps provider specifics/credentials in one server-side boundary; adds no runtime dependency; injectable opener/sleep/clock makes retries/rate pacing testable offline. Tests use deterministic fake providers and fixtures rather than live API calls. |
| Public catalog reads use opaque keyset cursors and 60s public cache headers | Stable pagination without offset scans; cursor payloads validated per endpoint so cross-endpoint/tampered cursors fail cleanly; no shared catalog cache layer until measured. |
| Catalog sync on-demand via CLI/Celery task; beat empty | Avoids unscheduled external API calls and unexpected writes; operators trigger documented full/incremental/refresh jobs; missing key is an explicit `not_configured` result with no synthetic data. |
| CI workflow calls verified Make targets | One source of truth between local and CI commands; verified remotely on GitHub Actions (`main`, run 52249304563 for Phase 1 and run 52260440042 for Phase 2 commit `8928e1d`; Phase 3 awaits commit/push). |

## 17. Known limitations after Phase 3

- Search/filter discovery, streaming availability/player, watchlists/history, recommendations, social features, Watch Party, admin endpoints/UI, and Telegram code do not exist yet by design. Catalog read endpoints and sync exist; `user_favorites`/favorite-genre/person tables exist without personalization APIs yet.
- Catalog sync is TMDB-only. It does not ingest standalone person biographies/translations (people come from credits and can be manually translated), episode-level credits, keywords/moods, or streaming availability. Live TMDB network calls are not exercised in automated tests (fixtures/client unit tests are the source of truth without a real key).
- Frontend has no auth/account or catalog UI yet; Phases 2–3 are API/backend-only. The `/fa` and `/en` pages remain the temporary infrastructure status shell until Phase 5 and must display TMDB attribution once catalog data is shown.
- No email verification, password reset, OAuth, or Telegram login flows exist yet; roles other than the CLI-bootstrapped first admin have no admin API surface yet.
- In Compose development services run source copied into images (no live reload); rebuild via `make dev` after source edits.
- GitHub Actions passes on GitHub-hosted Ubuntu for Phase 1 (run 52249304563) and Phase 2 (run 52260440042); Phase 3 is verified locally and awaits commit/push before remote CI can run. Production deployment, signing, and release automation remain Phase 13 work.
- Local HTTP only; cookies are therefore not `Secure` locally (they are `Secure` when `APP_ENV=production`). TLS/HSTS and production deployment topology are Phase 13 work.
- Base-image pulls can be slow/flaky in some networks; Playwright image comes from MCR because its browser CDN was unavailable during verification.
- Celery worker is single-concurrency (`solo` pool) and beat has no schedule; large production syncs and scheduled refreshes will need tuning in later phases. Catalog has no shared Redis cache layer yet (only HTTP `Cache-Control`).
