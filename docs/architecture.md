# MovieHub Architecture

Status: **Phases 0–6 implemented** (Phase 1 completed 2026-12-27; Phases 2–6 completed 2026-12-28; Phase 4 delivered the search/filter backend, Phase 5 delivered the bilingual responsive product UI, and Phase 6 delivered the streaming availability/subtitle schema, policy, ingestion, APIs, and where-to-watch UI). A follow-up on 2026-12-28 exercised live TMDB incremental sync with a developer-provided key (local `.env` only), fixed a TV subtype-flush ordering bug it exposed, and made real-backend E2E specs adapt to an empty or populated development catalog. Phase 5 (`1c79fad`) and Phase 6 (`2923217`) are committed and pushed; their CI runs exposed missing dev-DB migrations on fresh volumes, fixed in `fc84db4` (CI now runs `make migrate` and `scripts/verify.sh` asserts a migrated catalog API), whose [run 52317085345](https://github.com/D-A-R-93/MovieHub/actions/runs/52317085345) passed. This document describes both the implementation that exists today and the target architecture that later phases must follow. Sections about later domain features are designs, not claims that those features are implemented.

## 1. Goals and constraints

MovieHub is a Persian-first (RTL), bilingual (Persian/English, LTR) movie and TV discovery, personalization, and social platform. The foundation is built so that later phases can add catalog, streaming guidance, watch parties, personalization, social features, an admin panel, and a Telegram Mini App/bot without splitting into microservices prematurely.

Non-negotiable constraints:

- **Modular monolith first.** One deployable FastAPI application, one asynchronous worker process, one scheduler, and one Next.js application. Modules have explicit boundaries so a future extraction is possible, but no service is extracted without demonstrated need.
- **One browser origin.** Nginx publishes a single origin (`http://localhost:8080` locally). It sends `/api/` and `/health/` to FastAPI and every other path to Next.js. Browser code uses relative URLs only. This keeps cookies same-origin and makes the same frontend usable as a Telegram Mini App.
- **PostgreSQL is the source of truth.** Redis holds cache entries, rate limits, Celery broker/result data, and ephemeral real-time state. Redis is never the only home of durable data.
- **Rights-aware by design.** Metadata provider APIs do not grant streaming or redistribution rights. The product links to providers and plays only through integrations that are permitted to do so. There is no scraping of unauthorized streaming sites, no DRM circumvention, no re-encoding or redistribution of protected video, and no claim that availability implies a right to watch or to host a watch party.
- **Secrets stay server-side.** Provider credentials, bot tokens, signing keys, and database passwords live only in server environment variables or a secret manager. They are never committed, shipped to the browser, written to logs, or stored in the database. No third-party credential is required to start the stack or run tests; the optional server-side `TMDB_API_KEY` is used for live catalog and availability sync only (Phase 3/6), and the Telegram bot token remains reserved for Phase 12.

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
    cli.py               # operator commands (promote-admin, sync-catalog, sync-availability)
    core/                # settings, structured logging, errors, middleware
    db/                  # declarative base/mixins, async engine/session, registry
    api/                 # health router, dependencies, versioned API router
    integrations/
      provider.py        # normalized provider dataclasses/protocol/errors
      streaming/         # partner playback adapter protocol/registry (no partner adapters ship)
      tmdb/              # HTTP client, payload mapping, TMDB provider adapter
    modules/
      auth/              # password/JWT/cookies/CSRF/rate-limit, login/refresh/logout
      users/             # profile, preferences, account deletion
      audit/             # append-only audit log model/repository
      catalog/           # catalog models, sync, read API, cursor pagination/localization
      streaming/         # providers/sources/subtitles, policy, links, ingestion, availability API
    services/            # cross-cutting application services (readiness)
    worker/              # Celery app and tasks (system.ping, catalog.sync_tmdb, streaming.sync_availability)
  migrations/            # Alembic environment + revisions 0001_identity_audit .. 0004_streaming
  tests/                 # unit tests + integration tests (real PG/Redis/Celery)
frontend/
  src/app/[locale]/      # locale layout; home, search, titles/[identifier], people/[identifier], status
  src/app/api/health/    # internal container liveness route
  src/components/        # layout shell (header/footer), home/catalog/search/title/person views (title availability section), UI primitives
  src/i18n/              # locale configuration and direction helpers
  src/messages/          # fa.json, en.json
  src/lib/api/           # fetch client, Zod schemas, error classification/retry, TanStack Query hooks
  src/lib/               # routes, search-param validation, formatting, URL/image allowlists
  e2e/                   # Playwright E2E specs (foundation, search, catalog) through Nginx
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

Implemented modules: `auth`, `users`, `audit` (Phase 2), `catalog` (Phase 3 title/season/episode/genre/person/credit/external-rating/video read boundaries, extended in Phase 4 with search normalization, filtered discovery, and people search inside `mod::catalog` rather than a separate `search` module), and `streaming` (Phase 6 provider/source/subtitle schema, availability/subtitle reads, playback policy, URL validation, ingestion sync). Planned modules (by roadmap phase, not created yet): `watch_history`, `watchlist`, `collections`, `ratings`, `reviews`, `recommendations`, `watch_party`, `notifications`, `subscriptions`, `analytics`, `admin`. Very small related concerns may share a package, but ownership of tables and services stays explicit.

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
5. Routing reaches health endpoints or `/api/v1/...`. The versioned router currently mounts the Phase 2 auth routes (`/api/v1/auth/{register,login,refresh,logout}`), user routes (`/api/v1/users/me`, `/api/v1/users/me/profile`, `/api/v1/users/me/preferences`, `DELETE /api/v1/users/me`), the Phase 3 public catalog routes (`/api/v1/{titles,movies,tv-shows,seasons,episodes,genres,people}`), the Phase 4 public discovery routes (`/api/v1/search`, `/api/v1/search/people`, plus filters/sorts on `/api/v1/{titles,movies,tv-shows}`), and the Phase 6 public streaming routes (`GET /api/v1/titles/{identifier}/availability`, `GET /api/v1/titles/{identifier}/subtitles`).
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
- Collections use cursor pagination (`limit` plus an opaque `cursor`) with stable ordering; response metadata carries the next cursor. Offset pagination is avoided for large tables. Implemented in Phase 3: cursors are opaque base64url JSON payloads bound to each endpoint's keyset sort key (`limit` 1–100, default 20); malformed/cross-endpoint cursors return `400 invalid_cursor`; catalog responses use `Cache-Control: public, max-age=60` while error envelopes default to `no-store`. Phase 4 extends every listing/search cursor with a context fingerprint (`f`) computed over the normalized request shape (query, locale, kind, genre, year range, minimum rating, language, sort); changing or mixing cursors returns `400 invalid_cursor`, and pages stay stable when higher-ranked rows are inserted after page one.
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

## 8. Content rights, providers, and streaming (Phases 3 and 6 implemented; Phase 9 for watch party)

- **Implemented in Phase 3:** metadata (titles, credits, artwork URLs, official video references) enters only through the server-side `CatalogProvider` adapter; `app/integrations/tmdb/` is the only code that talks to TMDB, reads `TMDB_API_KEY` from server settings, enforces timeout/retry/rate pacing, normalizes payloads, and records sanitized errors. Only TMDB metadata, image URLs, IMDb IDs, official YouTube video keys (official trailers/clips), and air/release dates are stored — never video files or unofficial/unauthorized video links. TMDB attribution ("This product uses the TMDB API but is not endorsed or certified by TMDB") is documented and must be shown wherever TMDB data is displayed in product UI; Phase 5 renders it in the shared footer on every page in both locales. A missing key yields a clean `not_configured` result with no synthetic catalog rows.
- **Implemented in Phase 6 (revision `0004_streaming`, `app/modules/streaming/`, `app/integrations/streaming/`):**
  - **Rights policy is server-side and default-deny.** `streaming_providers` records `integration_type` (`deep_link`, `partner_api`, `manual`), `watch_party_allowed` (default false), and `is_active`. `streaming_sources` stores region, offer type, quality, availability window, and deep link. Credentials are never stored in these tables; no provider credential exists in frontend code or bundles.
  - **Playback policy (`streaming/policy.py`):** `deep_link` and `manual` offers are playable only when they have a valid allowlisted-HTTPS deep link; embed and watch-party are denied. `partner_api` offers require a registered, configured adapter in the server-side `PartnerAdapterRegistry`; embed additionally requires `adapter.embed_enabled`; session minting additionally requires `adapter.session_required`; watch party requires the database flag, the configured slug allowlist `STREAMING_WATCH_PARTY_ALLOWED_SLUGS`, and the adapter's own `watch_party_enabled` permission. Unknown integration types fail closed. **No partner adapter ships**, so partner API providers are disabled unless an operator registers and configures one.
  - **Partner sessions:** `PartnerPlaybackAdapter.create_session(...)` is the only path that mints partner playback sessions/tokens, called server-side after policy checks; sessions are returned to the caller transiently and never cached inappropriately; no partner session endpoint is exposed until an adapter exists.
  - **Link validation (`streaming/links.py`):** outbound deep links must be strict HTTPS URLs on `STREAMING_ALLOWED_DEEP_LINK_HOSTS` (default `["www.themoviedb.org"]`); URLs with credentials, fragments, control characters, non-443 ports, missing paths, or excessive length are rejected, preventing open redirects. Provider logo/homepage URLs use the same clean-HTTPS check without a host allowlist. Public availability responses still apply the deep-link allowlist, so a row that bypasses the service cannot leak an unvalidated link.
  - **Availability ingestion (`streaming/sync.py`):** `run_availability_sync` (CLI `sync-availability [--regions …]`, Celery `streaming.sync_availability`) reads watch-provider availability from the configured metadata provider for synced titles in `STREAMING_REGIONS` (default `["US"]`), creates/updates `streaming_providers`/`streaming_sources` for `deep_link` providers, deactivates stale active title-level sources for the requested regions, skips inactive/non-`deep_link` providers and duplicate offers, rejects invalid/evil deep links (sanitized partial error), isolates per-title transactions, and preserves provider policy flags. Missing `TMDB_API_KEY` returns `not_configured` without storing rows.
  - **Public APIs:** `GET /api/v1/titles/{identifier}/availability` (region, offer_type, quality, optional season_id or episode_id; active providers/sources, in-window dates, playable policy only; returns `playback:{mode,playable,embed_allowed,watch_party_allowed,session_required}`) and `GET /api/v1/titles/{identifier}/subtitles` (metadata only for `provider`/`licensed` rows on `STREAMING_ALLOWED_SUBTITLE_HOSTS`, default empty = default deny; never returns `source_url`). Both return `public, max-age=60` on success and standard error envelopes.
  - **Subtitles:** rows may be `provider`, `licensed`, or `user`; service writes require an uploader + clean HTTPS URL for user rows and allowlisted hosts for provider/licensed rows. No subtitle file download, upload API, or embedding is exposed; user upload/moderation flows are later phases.
  - **Frontend:** title-detail sidebar renders `TitleAvailabilitySection` from `useTitleAvailability`; only `playback.playable` offers with a clean HTTPS deep link become `Watch on {provider}` links (`safeHttpsUrl`, `target="_blank"`, `rel="noopener noreferrer"`); disallowed/unsafe rows are suppressed. When no permitted offers exist the honest `playback-unavailable` note remains. Watch-party eligibility is shown as informational copy only (no Watch Party exists yet).
- Metadata (titles, credits, artwork URLs, availability links) may come only from configured providers under their terms, with attribution. Provider credentials remain in server environment/secret storage and are read by server-side adapters only.
- `streaming_sources` links are opened at the provider; MovieHub does not embed, proxy, re-encode, download, or redistribute protected video unless a specific provider agreement explicitly permits it. No scraping, DRM circumvention, or proxying is implemented.
- A Watch Party (Phase 9) is rejected unless the selected title/source has a configured provider policy that permits shared watching. The product still does not transmit video: it synchronizes controls among participants while playback happens through the permitted provider's own player/embed. This check will be enforced server-side when creating or changing a room and re-checked on join, reusing the Phase 6 policy.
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
- Pagination uses keyset cursors over indexed columns, not deep offsets. Large tables (notifications, activity, audit logs) will be partitioned or retention-pruned when volume requires it. Phase 3 implements this for the public catalog read API with 60-second public cache headers; Phase 4 reuses it for search and filtered browse with context-bound cursor fingerprints, and search telemetry remains log-based (no query text logged). There is no shared Redis cache layer for catalog/search pages yet (to be added only when measured).
- Catalog sync writes (`catalog_sync_runs`, idempotent title upserts) happen in an explicit one-shot CLI call or Celery worker task, not on the API request path (public catalog and Phase 4 discovery routes are read-only).

## 10. Catalog, search, localization, and frontend UI (Phases 3–6 implemented)

Implemented in Phase 3 (revision `0002_catalog`, `app/modules/catalog/`, `app/integrations/{provider.py,tmdb/}`):

- **Schema:** `titles` supertype + 1:1 `movies`/`tv_shows` subtypes, normalized translation tables (`title_translations`, `genre_translations`, `person_translations`, `season_translations`, `episode_translations`), `genres`/`title_genres`, `people`/`credits`, `seasons`/`episodes`, `title_external_ids`, `title_external_ratings`, `title_videos`, `catalog_sync_runs`, plus title-level favorite link tables (`user_favorites`, `user_favorite_genres`, `user_favorite_people`; APIs later). Merge pointers (`merged_into_title_id`, `merged_into_person_id`) resolve aliases to canonical rows; soft-deleted rows are excluded from listing and lookup.
- **Provider boundary and sync:** a normalized `CatalogProvider` interface with typed provider errors isolates TMDB. `TmdbHttpClient` (stdlib `urllib.request`, injectable opener/sleep/monotonic) enforces timeout, minimum request interval, retries on 429/5xx/network errors with exponential backoff or capped numeric `Retry-After`, maps 404 to `ProviderNotFoundError`, and returns sanitized errors that never include credentials, URLs, or provider payload dumps. Mapping normalizes movie/TV statuses, en/fa/original translations (filtered to wanted locales), genres, cast/crew (filtered/deduped), TV creators, official YouTube videos, images/IMDb IDs, and seasons/episodes (fa payload merged with English; English fallback if fa fetch fails).
- **Sync jobs:** `CatalogSyncService` supports `full` (popular + top-rated lists up to `TMDB_SYNC_PAGES` pages), `incremental` (one page of popular movies/TV), and `refresh` (stored external IDs only). Upserts are idempotent per `(provider, media_type, external_id)`, create stable slugs, resolve existing merged aliases to canonical titles, update existing rows without duplicates, record `items_processed/created/updated/skipped/failed`, and finish as `succeeded`/`partial`/`failed` with sanitized `error_summary`. A partial unique index prevents two concurrent runs for the same `(provider, job_type)`. A missing key returns `not_configured` and writes nothing. Newly created `tv_shows` subtype rows are flushed before seasons/episodes are inserted so seasons cannot violate the `seasons.title_id → tv_shows.title_id` foreign key when no other statement flushed the pending subtype. CLI `sync-catalog` and Celery task `catalog.sync_tmdb` call the same service; beat scheduling remains intentionally empty. Live incremental sync was exercised on 2026-12-28 with a developer-provided key: 40 titles, 397 seasons, 55,513 episodes, 1,407 people, 1,569 credits, 1,097 videos; 2 TV shows failed in the first run due to the subtype-flush bug, were fixed, and succeeded on retry.
- **Localized read API:** public routes under `/api/v1` for titles, movies, TV shows, seasons, episodes, genres, people/credits, external ratings, and videos; identifier lookup by UUID or slug follows merged aliases; kind-specific detail routes 404 on kind mismatch. Localized fields resolve in the documented fallback order: requested locale → original language when a translation exists → English → Persian → any available translation (sorted) → original source title/label. Each localized response reports `localized_locale`; sync does not synthesize original-language translation rows. Lists use opaque keyset cursor pagination per endpoint sort key; `AppError` envelopes cover `404 not_found`, `400 invalid_cursor`, and `422 validation_error`.
- **Attribution/rights:** External ratings store source URLs and IMDb IDs come from provider external IDs; only official YouTube trailers/clips are stored as video references; no media is proxied or redistributed.

Implemented in Phase 4 (revision `0003_search_indexes`, `app/modules/catalog/{search.py,pagination.py,repository.py,service.py,router.py}`):

- **Normalization:** SQL function `mh_search_normalize(text)` (`IMMUTABLE STRICT PARALLEL SAFE`) applies `normalize(..., NFKD)`, strips combining marks/harakat/tatweel/ZWNJ/bidi controls, folds Arabic letters to Persian forms (`ي→ی`, `ك→ک`, `ة→ه`, `أ/إ/آ/ٱ→ا`, `ى/ئ→ی`, `ؤ→و`, `ء` removed), lowercases, collapses whitespace, and trims. Python `normalize_search_text` mirrors it; an integration test compares SQL and Python outputs directly. Matching uses the `simple` regconfig (no stemming/stopword assumptions).
- **Indexes:** `pg_trgm` plus 9 GIN indexes on normalized original/localized names and title overviews (`ix_titles__original_title_fts`, `ix_titles__original_title_trgm`, `ix_title_translations__title_fts`, `ix_title_translations__overview_fts`, `ix_title_translations__title_trgm`, `ix_people__original_name_fts`, `ix_people__original_name_trgm`, `ix_person_translations__name_fts`, `ix_person_translations__name_trgm`), with exact definitions and downgrade behavior in [database.md](database.md). No new tables.
- **Search semantics:** public `GET /api/v1/search` and `GET /api/v1/search/people` require a 1–200 character `q`. Matching is FTS `@@` (via `websearch_to_tsquery('simple', q_norm)`) OR trigram similarity `%` plus an exact normalized match term; OR token semantics apply. Ranking is computed in SQL: translation score = locale weight (`1.0` requested locale else `0.7`) × (`3 × ts_rank_cd(title) + 0.75 × ts_rank_cd(overview) + 0.5 × similarity(title, q) + 5 if exact title`); original title score = weight (`1.0` when `original_language == locale` else `0.7`) × (`3 × ts_rank_cd + 0.5 × similarity + 5 if exact`); original person score = `0.8` × the same title-less formula; each score is rounded to 6 decimals and zero when the record does not match. Final rank is `round(greatest(original_score, coalesce(max(translation_score), 0)), 6)`; ties break by id. People search excludes `merged_into_person_id IS NOT NULL`. Blank normalized queries return an empty page with `200`. Query values are always bound parameters; punctuation/wildcards are data.
- **Filters and sorts:** browse routes accept `genre` (slug/UUID; unknown identifiers return an empty page), `year_from`/`year_to` (inclusive, undated titles excluded when set), `min_rating` (inclusive), `language` (case-insensitive original language), and `kind` on `/titles`/search; `/movies` and `/tv-shows` fix kind. Sorts are allowlisted: browse `popularity|rating|release_date`; search adds `relevance` (default). Invalid year ranges return the `422 validation_error` envelope with `query.year_from` details.
- **Cursors and caching:** listing/search cursor payloads carry a 16-hex SHA-256 fingerprint `f` over the canonical request context: browse and title search bind `kind`, trimmed/lowercased `genre`, `year_from`, `year_to`, decimal-string `min_rating`, trimmed/lowercased `language`, `sort`, and for title search also `scope`, normalized `q`, and `locale`; people search binds only `scope`, normalized `q`, and `locale`. Validation uses constant-time comparison; missing/mismatched/cross-endpoint/tampered cursors return `400 invalid_cursor`. Keyset conditions use the rounded rank + id for relevance and sort key tuple + id otherwise, keeping pages stable under inserts. Successful responses keep `Cache-Control: public, max-age=60`; errors use `no-store`.
- **Query shape and budget:** grouped translation-match aggregates are explicit `MATERIALIZED` CTEs so PostgreSQL scores each matched translation/person row once instead of inlining the aggregate and rescanning it per outer row (observed pathological nested-loop plan on the 408-row seed fixture; materializing reduced the isolated budget test from ~1.2 s per query to well under the 1.0 s p95 budget). A 60-request integration budget test over 6 query shapes at 408 seeded titles asserts p95 < 1.0 s. No separate search engine is introduced; a larger-corpus `EXPLAIN`/cache review remains a later-phase task when measured.

Deferred follow-up (not implemented in Phase 6):

- **Streaming-availability filter:** provider availability, offer type, and region filters on the catalog/search API and search form remain deferred now that `streaming_sources` exists; keep availability default-denied by policy when added.

### Frontend product UI (Phase 5 implemented)

- **Routing and locale:** Next.js 16 App Router under `src/app/[locale]/` with `fa` (default, `dir="rtl"`) and `en` (`dir="ltr"`); `/` redirects to `/fa`; unknown locales (including nested paths such as `/zz/search`) return 404. Routes: home (`/[locale]`), search/discovery (`/[locale]/search`), title detail (`/[locale]/titles/[identifier]`), person detail (`/[locale]/people/[identifier]`), and diagnostics (`/[locale]/status`). `<html lang dir>` is set in the locale layout; all visible copy comes from `src/messages/{fa,en}.json`.
- **Design system:** Tailwind CSS v4 tokens in `globals.css` (dark cinematic surfaces, accent, Persian-capable font stack, spacing, radii, focus ring, reduced-motion-aware motion) and shadcn-style primitives under `src/components/ui/` (`Button`, `Card`, `Badge`, `Alert`, `Input`, `Select`, `Skeleton`, `EmptyState`). Shell components `SiteHeader` (skip link, `aria-current` navigation, quick search, locale switch preserving path/query) and `SiteFooter` (exact TMDB attribution) wrap every page. Layouts use logical properties so RTL and LTR mirror; components use semantic landmarks, one `h1` per page, labeled controls, and visible focus.
- **Data fetching:** components never call absolute backend/internal hosts and never call TMDB. `src/lib/api/client.ts` builds relative `/api/v1/...` URLs, parses the `{error:{code,message,request_id,details?}}` envelope into `ApiError`, supports timeouts/abort, and validates every payload with Zod schemas (`schemas.ts`). TanStack Query hooks (`hooks.ts`) key queries by locale, identifier, and all filter/cursor values; infinite queries consume `next_cursor`. `errors.ts` classifies failure kinds (`not_found`, `validation`, `invalid_cursor`, `unavailable`, network/5xx) and retries only network/5xx once.
- **State and URL sync:** `src/lib/search-params.ts` parses, validates (year range, language code, rating bounds, allowed kinds/sorts), serializes, and describes search state; invalid URL filters render per-field alerts and disable result fetching until corrected; invalid filter form input blocks navigation; Reset all clears to a clean URL; title filters are dropped in people mode. Locale switching preserves path and query.
- **Honest states and rights-aware UI:** every data view handles loading, empty, error/retry, and not-found explicitly. An empty catalog shows `catalog-empty`/`search-empty`/`people-empty` copy and no fabricated rows; a populated catalog shows real rows instead. Title playback (Phase 6) renders `TitleAvailabilitySection`: loading skeleton, error with retry, localized offers with offer-type/quality badges, watch-party eligibility copy, provider logos via allowlisted `MediaImage`, and external `Watch on {provider}` links only for policy-permitted offers with clean HTTPS deep links; when no permitted offer exists it keeps the honest playback-unavailable panel explaining that no authorized provider is configured and that MovieHub does not scrape, host, proxy, or bypass DRM. Only official YouTube video references are shown, as external links (`target="_blank" rel="noopener noreferrer"`); unsafe rating-source links are suppressed. `MediaImage` loads only allowlisted TMDB image hosts and otherwise renders a placeholder. The readiness panel from Phase 1 now lives at `/[locale]/status`; the temporary status-only `/fa`/`/en` pages were replaced by product pages.
- **Search, title, and person views:** home rails (popular movies/TV) with per-rail error/retry; search with title/people scopes, filters, sorts, cursor pagination, and honest no-query vs no-results empties; title detail with metadata, cast/crew links, official videos, ratings, and TV seasons accordion that lazy-loads episodes; person detail with biography/details/paginated credits and fallbacks.

## 10a. Frontend architecture and constraints

- The frontend is a single Next.js application served behind the same Nginx origin as the API; browser requests go to relative `/api/...` and `/health/...` paths only. The internal `/api/health` route stays unexposed through Nginx and serves only the container healthcheck.
- No provider credentials, TMDB keys, or secrets exist in frontend code or bundles; the frontend never contacts TMDB or any streaming provider directly. External navigation is limited to validated HTTPS URLs via `safeHttpsUrl` (availability deep links) and http/https via `safeExternalUrl`; image URLs to the TMDB image host via `isAllowedTmdbImageUrl`. The frontend never renders non-playable offers or non-HTTPS deep links.
- The production target uses Next standalone output and a non-root user; development Compose bakes frontend source into the image, so rebuild the frontend service after code edits.
- Attribution: the shared footer renders "This product uses the TMDB API but is not endorsed or certified by TMDB." on every route in both locales; `scripts/verify.sh` and E2E assert its presence whenever TMDB-backed data can appear.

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

- **Backend unit/API:** pytest; settings validation, middleware, error envelopes, health readiness states with injected fakes, Celery task tests, password/JWT/cookie/CSRF helpers, request schema validation, TMDB HTTP client retry/backoff/rate-limit sanitization, TMDB payload mapping/season merging with fixture payloads, provider path/params validation, Phase 4 normalization/cursor helper unit tests (`tests/test_catalog_search.py`), and Phase 6 link-validation/policy/partner-adapter unit tests (`tests/test_streaming_policy.py` and related). Tests never require network services unless marked `integration`; no test calls the live TMDB API.
- **Backend integration:** run inside the Compose network against real PostgreSQL and real Redis (`moviehub_test` and Redis DB 15); Celery task tests use in-process dispatch/deterministic fakes and the Phase 1 stack test covers a live `system.ping` round trip. `TEST_DATABASE_URL` must target a database ending in `_test` (created by the Postgres entrypoint init script), Redis test URL must use DB 15; tests refuse to run otherwise. Unit tests use safe placeholder env vars from `conftest.py`. Integration coverage includes Alembic downgrade-to-base + upgrade-to-head through `0004_streaming` (tables, constraints, partial/expression indexes, 9 GIN search indexes, streaming constraints/indexes), catalog sync with a deterministic fake provider (idempotency, merge alias resolution, seasons/episodes, error statuses, `already_running`, missing-key CLI, and a regression test for flushing a newly created TV subtype before seasons when existing genres/people trigger no other flush), Phase 3 catalog API contract tests (cursor pagination, localization fallback, aliases/soft delete, error envelopes/cache headers), Phase 4 search/discovery tests (`tests/integration/test_catalog_search.py`), Phase 6 streaming tests (`tests/integration/test_streaming_sync.py` and `test_streaming_api.py`: region/offer/quality/window availability, query validation, TV season/episode targets, default-deny rights policy/watch party, partner adapter sessions with fixture adapters only, subtitle licensing/host allowlists, service invariants, DB constraints, cascades/restricts, idempotent ingestion, stale deactivation, per-title failure isolation, missing-key not-configured behavior), plus the Phase 2 auth/user/rate-limit/audit coverage. Backend tests total **271 passing** (206 unit + 65 integration); `tests/conftest.py` pins `tmdb_api_key=None` so a developer's local key in the Compose environment cannot leak into missing-key unit tests.
- **Frontend unit/component:** Vitest + Testing Library + jsdom (`src/test/setup.ts` registers RTL cleanup and a plain `next/image` mock). Unit suites cover `client.ts` (URL building, envelope/schema/network/abort errors), `errors.ts`, `format.ts`, `url.ts` (including `safeHttpsUrl`), `routes.ts`, `search-params.ts` (parse/serialize/validate/describe), and `i18n/config.ts`. Component suites mock `@/lib/api/hooks` and `next/navigation` and run against the real message catalogs: `readiness-panel`, `title-card`, `home-experience`, `search-experience`, `title-detail-view` (including availability offers/unsafe-link suppression/watch-party/empty/loading/error), `person-detail-view`, and `site-header`. Total **14 files, 97 tests passing**.
- **End-to-end:** Playwright specs (`e2e/foundation.spec.ts`, `e2e/search.spec.ts`, `e2e/catalog.spec.ts`) run through Nginx in a dedicated `mcr.microsoft.com/playwright:v1.66.1-noble` tool container, never inside app images; **21 tests passing** after Phase 6. Real-backend tests use `e2e/helpers.ts` (`waitForCatalogSettled`, `waitForSearchSettled`, `waitForPeopleSettled`) to wait for either the honest empty-state test id or real result cards, then assert the matching state (empty copy + zero cards, or visible cards + no empty notice). They cover the `/` → `/fa` redirect, bilingual shell/landmarks/skip link, exact TMDB attribution, home catalog honesty, quick search, live `/status` readiness (`/health/ready`), labeled search controls, invalid form/URL filters, Reset all, people scope/scope switch, locale switch preserving path+query, responsive no-overflow/no-single-h1 checks at desktop and mobile viewports, and unknown title/person 404s. Deterministic populated-state tests still install `page.route` API fixtures (home rails, movie/TV detail including official-video filtering, permitted fixture provider availability with unsafe/non-playable suppression, lazy episodes, person detail, cursor pagination, people cards) so CI without a TMDB key exercises populated UI too.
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
| Bilingual typed API client with Zod schemas and TanStack Query | Keeps frontend payloads checked against the `/api/v1` contract, centralizes envelope error classification/retry, and keeps URL state in sync with active filters/cursors without server-side API proxying. |
| Honest empty/playback states | The development catalog may be empty (no key/sync) or populated (local live sync), and no playback provider is configured; the UI must never fabricate catalog rows or imply playback availability. Empty views say so explicitly; populated views render real rows. Title pages show permitted where-to-watch deep links only when the API returns playable offers, otherwise explain that no authorized provider is configured and point to official trailer links only. |
| Streaming rights policy is server-side and default-deny | Availability rows never imply playback permission: deep links must pass an allowlisted HTTPS check, `partner_api` requires a registered/configured adapter, embed requires adapter permission, watch party requires the DB flag + server slug allowlist (+ adapter permission for partner APIs), and unknown integration types fail closed. No partner adapters ship, so nothing embeds or proxies video by default. |
| Strict HTTPS link validation (no open redirects) | Deep links and subtitle/source URLs are validated with allowlisted hosts (deep links default `www.themoviedb.org`; subtitle hosts default empty), rejecting credentials, fragments, control characters, non-443 ports, missing paths, and oversized URLs. The frontend applies a second HTTPS-only check before rendering any external availability link. |
| No partner adapters shipped; sessions minted only server-side | Credentials and partner session tokens stay server-side; the adapter protocol (`PartnerPlaybackAdapter`, registry, policy) is implemented and tested with fixture adapters only, documenting the integration point without claiming a live partner. |
| Availability ingestion shares the TMDB provider boundary | Watch-provider offers are ingested only from the configured metadata provider with the same timeout/retry/sanitization guarantees; invalid deep links are rejected and recorded as partial errors; missing credentials disable the integration cleanly (`not_configured`, no rows). |
| TMDB attribution in the shared footer | One always-rendered surface guarantees the required attribution on every page in both locales; `verify.sh` and E2E assert the exact text. |
| Route-mocked Playwright fixtures for populated states | Exercises populated rails/detail/pagination flows deterministically in CI (no TMDB key) without shipping fake catalog data in the database or app; real-backend E2E adapts to empty or populated development catalogs using state-agnostic settle helpers and asserts the honest state that is actually present. |
| Phase 1 status shell folded into `/[locale]/status` | Preserves live readiness diagnostics while freeing `/fa` and `/en` for the product home pages. |
| TMDB adapter behind a normalized provider interface, HTTP via stdlib `urllib.request` | Keeps provider specifics/credentials in one server-side boundary; adds no runtime dependency; injectable opener/sleep/clock makes retries/rate pacing testable offline. Tests use deterministic fake providers and fixtures rather than live API calls. |
| Public catalog reads use opaque keyset cursors and 60s public cache headers | Stable pagination without offset scans; cursor payloads validated per endpoint so cross-endpoint/tampered cursors fail cleanly; no shared catalog cache layer until measured. |
| Catalog sync on-demand via CLI/Celery task; beat empty | Avoids unscheduled external API calls and unexpected writes; operators trigger documented full/incremental/refresh jobs; missing key is an explicit `not_configured` result with no synthetic data. Newly created TV subtype rows are flushed before season inserts; live incremental sync on 2026-12-28 exposed the ordering bug, now covered by a regression test. |
| PostgreSQL FTS/trigram with SQL normalization mirrored in Python | Keeps the database index expressions and application behavior identical, supports Persian/Arabic diacritic and letter-variant matching, and avoids adding a search engine dependency before scale requires it. Integration tests assert SQL/Python parity and index presence. |
| Cursor fingerprint binding request context | Prevents cross-query/filter/sort cursors from silently returning wrong pages or bypassing validation; keyset predicates keep pages stable under concurrent inserts. |
| Materialized match CTEs for search scoring | Prevents PostgreSQL from inlining grouped text-scoring subqueries and rescanning them per outer row; verified by a 60-request p95 budget test at 408-title seed scale. |
| CI workflow calls verified Make targets | One source of truth between local and CI commands; verified remotely on GitHub Actions (`main`, run 52249304563 for Phase 1, run 52260440042 for Phase 2 commit `8928e1d`, run 52280070874 for Phase 3 commit `f3e18b6`, and run 52290961615 for Phase 4 commit `125bcfb`; Phase 5 `1c79fad` run 52304677891 and Phase 6 `2923217` run 52313372948 failed on a fresh, unmigrated CI database; fix `fc84db4` added a `make migrate` CI step and a catalog API check to `scripts/verify.sh`, and run 52317085345 succeeded). |

## 17. Known limitations after Phase 6

- Watchlists/history, recommendations, social features, Watch Party (Phase 9), admin endpoints/UI, and Telegram code do not exist yet by design. Catalog read/search/filter endpoints, sync, public streaming availability/subtitle metadata, and the public frontend product UI exist; `user_favorites`/favorite-genre/person tables exist without personalization APIs yet.
- The frontend has no auth/account screens; Phase 2 auth APIs remain JSON endpoints. Product pages are public and client-data-driven from `/api/v1`.
- Streaming availability is metadata + external deep links only. No partner adapter ships, so `partner_api` providers are disabled/unplayable and no embed or partner session path is exposed; there is no embedded player UI, no video hosting/proxying, and no scraping. The development database has no availability rows unless an operator runs `sync-availability` (TMDB watch providers) or writes rows through `StreamingService`; without permitted offers the title page keeps the honest playback-unavailable panel. The streaming-availability filter on search/browse is a deferred follow-up. Watch-party eligibility is displayed as policy metadata only; Watch Party arrives in Phase 9 and must enforce the same server-side policy.
- Subtitle support is metadata only: no subtitle download/upload API or UI, no embedded subtitle tracks; `provider`/`licensed` rows are only surfaced when the configured subtitle host allowlist permits their URL, and the default allowlist is empty. User subtitle upload/moderation flows are not implemented.
- Availability ingestion was verified with deterministic fake availability providers, not a live TMDB watch-providers run; the developer TMDB key is only in local `.env` and automated tests never call live APIs.
- Populated-state UI flows are verified by Vitest component tests, route-mocked Playwright fixtures (including a permitted fixture availability provider), and — locally on 2026-12-28 — against a development catalog populated by live TMDB incremental sync (40 titles). Automated CI still has no TMDB key, so deterministic fixtures remain the CI source of truth; real-backend E2E adapts to either catalog state.
- Accessibility is verified structurally/responsively (labels, landmarks, skip link, single `h1`, focus-visible styles, ARIA state, no horizontal overflow at 1280×800 and 390×844, RTL/LTR). No automated axe-core or Lighthouse audit is wired into CI yet; adding one needs a dependency decision and is planned for Phase 13 or earlier.
- Phase 4 search is PostgreSQL FTS (`simple`) + trigram at a 408-title seed fixture scale; ranking is lexical/similarity without stemming, synonyms, keywords/moods, or separate search engine. The query budget has not been measured at production corpus size; no shared Redis catalog/search cache exists beyond HTTP `Cache-Control: public, max-age=60`.
- The streaming-availability filter on search/browse is a deferred follow-up (not part of Phase 6). People search is name-only; standalone person biographies/translations are not synced from TMDB (person pages fall back to stored values and show a no-biography message).
- Catalog sync is TMDB-only. It does not ingest standalone person biographies/translations (people come from credits and can be manually translated), episode-level credits, keywords/moods, or streaming availability. Automated tests never call the live TMDB API (fixtures/client unit tests are the source of truth; CI has no key). Live incremental sync was exercised manually on 2026-12-28 with a developer key stored only in the local git-ignored `.env`: it exposed and verified the fix for the TV subtype-flush FK bug, populated the development catalog with 40 titles (397 seasons, 55,513 episodes, 1,407 people, 1,569 credits, 1,097 videos), and live search/detail responses were checked in English and Persian. Long-running daily/long shows dominate episode counts and made the first sync take ~16 minutes; per-title season/episode ingestion has no cap or batching yet. Non-Latin original titles without a transliterated name can fall back to generic slugs such as `title-tv-<tmdb id>`.
- No email verification, password reset, OAuth, or Telegram login flows exist yet; roles other than the CLI-bootstrapped first admin have no admin API surface yet.
- In Compose development services run source copied into images (no live reload); rebuild via `make dev` after source edits.
- GitHub Actions passes on GitHub-hosted Ubuntu for Phase 1 (run 52249304563), Phase 2 (run 52260440042), Phase 3 commit `f3e18b6` (run 52280070874), and Phase 4 commit `125bcfb` (run 52290961615). Phase 5 `1c79fad` (run 52304677891) and Phase 6 `2923217` (run 52313372948) failed in CI because fresh volumes had no migrated schema; fix commit `fc84db4` ([run 52317085345](https://github.com/D-A-R-93/MovieHub/actions/runs/52317085345)) runs `make migrate` before verify and adds a migrated-catalog assertion to `scripts/verify.sh`, and passed. Production deployment, signing, and release automation remain Phase 13 work.
- Local HTTP only; cookies are therefore not `Secure` locally (they are `Secure` when `APP_ENV=production`). TLS/HSTS and production deployment topology are Phase 13 work.
- Base-image pulls can be slow/flaky in some networks; Playwright image comes from MCR because its browser CDN was unavailable during verification.
- Celery worker is single-concurrency (`solo` pool) and beat has no schedule; large production syncs and scheduled refreshes will need tuning in later phases. Catalog/search has no shared Redis cache layer yet (only HTTP `Cache-Control`).
