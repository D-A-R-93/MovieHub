# MovieHub Architecture

Status: **Phase 0 and Phase 1 implemented** (2026-12-27). This document describes both the foundation that exists today and the target architecture that later phases must follow. Sections about domain features are designs, not claims that those features are implemented.

## 1. Goals and constraints

MovieHub is a Persian-first (RTL), bilingual (Persian/English, LTR) movie and TV discovery, personalization, and social platform. The foundation is built so that later phases can add catalog, streaming guidance, watch parties, personalization, social features, an admin panel, and a Telegram Mini App/bot without splitting into microservices prematurely.

Non-negotiable constraints:

- **Modular monolith first.** One deployable FastAPI application, one asynchronous worker process, one scheduler, and one Next.js application. Modules have explicit boundaries so a future extraction is possible, but no service is extracted without demonstrated need.
- **One browser origin.** Nginx publishes a single origin (`http://localhost:8080` locally). It sends `/api/` and `/health/` to FastAPI and every other path to Next.js. Browser code uses relative URLs only. This keeps cookies same-origin and makes the same frontend usable as a Telegram Mini App.
- **PostgreSQL is the source of truth.** Redis holds cache entries, rate limits, Celery broker/result data, and ephemeral real-time state. Redis is never the only home of durable data.
- **Rights-aware by design.** Metadata provider APIs do not grant streaming or redistribution rights. The product links to providers and plays only through integrations that are permitted to do so. There is no scraping of unauthorized streaming sites, no DRM circumvention, no re-encoding or redistribution of protected video, and no claim that availability implies a right to watch or to host a watch party.
- **Secrets stay server-side.** Provider credentials, bot tokens, signing keys, and database passwords live only in server environment variables or a secret manager. They are never committed, shipped to the browser, written to logs, or stored in the database. Phase 1 needs no third-party credentials at all.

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
    Providers["External metadata providers\n(TMDB and others, later phases)\nserver-side adapters only"]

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
    core/                # settings, structured logging, errors, middleware
    db/                  # async engine/session primitives, Redis client
    api/                 # health router, dependencies, versioned API router
    services/            # cross-cutting application services (readiness)
    worker/              # Celery app and tasks
  migrations/            # Alembic environment; no domain revisions yet
  tests/                 # unit/API tests + integration tests (real PG/Redis/Celery)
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

Phase 1 intentionally contains **no empty domain-module scaffolds**. Each domain module arrives in its phase inside `backend/app/modules/<name>/` (or an equivalent flat package if the module is tiny) with the same internal shape:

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

Planned domain modules (by roadmap phase, not created yet): `auth`, `users`, `catalog` (with `movies`, `tv_shows`, `seasons`, `episodes`, `genres`, `people` boundaries inside it), `search`, `providers`/`streaming`, `subtitles`, `watch_history`, `watchlist`, `collections`, `ratings`, `reviews`, `recommendations`, `watch_party`, `notifications`, `subscriptions`, `analytics`, `admin`. Very small related concerns may share a package, but ownership of tables and services stays explicit.

## 4. Current runtime topology

| Service | Role | Healthcheck (purpose) |
| --- | --- | --- |
| `postgres` | Primary database; creates the isolated `moviehub_test` database on first init | `pg_isready` |
| `redis` | Cache, broker, result backend, future real-time state; AOF enabled | `redis-cli ping` |
| `backend` | FastAPI via Uvicorn (`app.main:create_app --factory`) | HTTP `GET /health/live` — liveness only, dependency-free |
| `worker` | Celery worker, single concurrency, `solo` pool in Phase 1 | `celery inspect ping` to that container's node |
| `scheduler` | Celery beat; no schedule entries yet | PID 1 command line contains `celery ... beat` |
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
5. Routing reaches health endpoints or `/api/v1/...`. Phase 1 mounts the versioned router with no product routes.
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
- Collections use cursor pagination (`limit` plus an opaque `cursor`) with stable ordering; response metadata carries the next cursor. Offset pagination is avoided for large tables.
- Input validation with Pydantic schemas; authorization and object-level checks in services; 404 is returned instead of 403 when revealing existence would leak private resources.
- API schemas are separate from ORM models. Database columns are never returned automatically.
- OpenAPI in non-production is generated from the app; CI checks type-safety and tests, not a hand-maintained schema copy.
- Error envelope and request-ID behavior above apply to every route, including future modules.

## 7. Identity and authentication design (Phase 2, then Phase 12)

Phase 1 installs a validated `JWT_SECRET` and the settings rules needed by auth, but no auth code or identity tables exist yet.

- **Web login:** email + password uses Argon2id hashes (never reversible encryption). Optional OAuth identities attach to `user_identities`.
- **Telegram Mini App login:** the server receives Telegram `initData` and validates its HMAC signature with the bot token server-side, checks `auth_date` freshness, and rejects unsigned or replayed payloads. Client-supplied `user.id`, username, or profile fields are treated as untrusted input until that validation succeeds. The bot token is server-only.
- **Sessions:** short-lived access JWT plus a rotating opaque refresh token. Only a SHA-256 hash of the refresh token is stored in `auth_sessions`. Refresh reuse revokes the session family. Browsers use `HttpOnly`, `Secure` (in production), `SameSite=Lax` cookies. State-changing cookie-authenticated requests require a CSRF token; the CSRF header is already in the CORS allowlist.
- **Admin/RBAC:** roles (`user`, `moderator`, `admin`) enforced by service-layer policies, never by client-side route hiding alone. Admin audit entries go to `audit_logs`.
- **Rate limiting:** Redis counters for login, registration, review posting, report filing, watch-party creation, and bot endpoints. Limits are keyed on user id and privacy-preserving network identifiers, not raw forwarded headers blindly.
- **Privacy:** IP addresses are hashed for abuse detection/session metadata; raw IPs are not used for analytics. Account deletion is a service workflow: revoke sessions, remove identities, soft-delete or anonymize content according to policy, and retain only legally needed audit rows.

## 8. Content rights, providers, and streaming (Phases 3, 6, 9)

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
- Pagination uses keyset cursors over indexed columns, not deep offsets. Large tables (notifications, activity, audit logs) will be partitioned or retention-pruned when volume requires it.

## 10. Catalog, search, and localization (Phases 3–5)

- Catalog sync runs in Celery, records progress in `catalog_sync_runs`, is idempotent per provider external ID, and never exposes provider payloads directly. A failed sync leaves existing data intact and records sanitized errors.
- Search starts in PostgreSQL with full-text search and trigram indexes on localized names/overviews, plus filtered browing by genre, year, rating, provider availability, and language. A search engine is not added until PostgreSQL limits are measured.
- Localized fields resolve in a documented fallback order: requested locale → original language when a translation exists → English → Persian → any available translation → original source title. Transliteration is a display/search aid, not a replacement for translations.
- Frontend: `/fa` is the default locale and `/en` is English; the root path redirects to `/fa`. Document language and direction are set on `<html>` (`lang="fa" dir="rtl"` / `lang="en" dir="ltr"`). Layout uses CSS logical properties so components mirror correctly. Phase 5 builds the real design system; the Phase 1 page is only an infrastructure status shell.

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
- **Audit:** moderation actions and administrative changes are recorded in dedicated tables; append-only operational records are kept separate from user-facing activity feed.
- **Health and probes:** as in section 4. Liveness never depends on external services; readiness reflects dependencies with bounded timeouts.
- **Local operations:** structured logs from every container go to stdout (`make logs`); `make ps` shows health; `make verify` asserts endpoints and service health. No raw `.env` mounting into containers.

## 15. Testing architecture

- **Backend unit/API:** pytest; settings validation, middleware, error envelopes, health readiness states with injected fakes, Celery ping task. Tests never require network services unless marked `integration`.
- **Backend integration:** run inside the Compose network against real PostgreSQL and Redis and a live Celery worker. `TEST_DATABASE_URL` must target a database ending in `_test` (created by the Postgres entrypoint init script), Redis test URL must use DB 15; tests refuse to run otherwise. Unit tests use safe placeholder env vars from `conftest.py`.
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
| Temporary Phase 1 UI | Proves bilingual direction and readiness without pretending product design/catalog is finished; Phase 5 owns product design. |
| CI workflow calls verified Make targets | One source of truth between local and CI commands; verified remotely on GitHub Actions (`main`, run 52249304563). |

## 17. Known foundation limitations

- No domain tables, migrations, auth, catalog, streaming, watch party, personalization, social, admin, or Telegram code exists yet by design.
- No product UI or fake catalog data; Phase 1's page is a temporary status shell.
- In Compose development services run source copied into images (no live reload); rebuild via `make dev` after source edits.
- GitHub Actions foundation job passes on GitHub-hosted Ubuntu; production deployment, signing, and release automation remain Phase 13 work.
- Local HTTP only; TLS/HSTS and production deployment topology are Phase 13 work.
- Base-image pulls can be slow/flaky in some networks; Playwright image comes from MCR because its browser CDN was unavailable during verification.
