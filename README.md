# Job Hunt Dashboard

[![CI](https://github.com/urjamodi24/Job-Hunt-Dashboard/actions/workflows/ci.yml/badge.svg)](https://github.com/urjamodi24/Job-Hunt-Dashboard/actions/workflows/ci.yml)

**Track every job application in one place, saved in one click from LinkedIn or Naukri, even when the network drops.**

FastAPI + MySQL backend, React dashboard, and a Chrome extension with an offline outbox.

> **Live demo:** _TODO: add the URL after deploying (see [docs/deploy.md](docs/deploy.md))._

## Highlights

All numbers were measured on a local laptop (Ryzen 5 4600H, Docker). None of them come
from production.

- **0 duplicates, 0 lost saves** in a chaos test: 3 runs × 220 saves with 30% of requests
  failing on purpose, half of them *after* the save was committed
  ([details](docs/perf/chaos-outbox.md)).
- **Dashboard in exactly 4 SQL queries**, enforced by a test that counts statements.
- **A composite index cut the dashboard's main scan from 10,000 rows to 1,467** (8.9 ms →
  0.33 ms for that step), measured with `EXPLAIN ANALYZE` ([details](docs/perf/dashboard-explain.md)).
- **Load test (k6, 50 users, 2 min):** adding jobs p95 377 ms at 42 req/s with 0 errors.
  The dashboard on a 10k-row account reached p95 1.06 s at 36 req/s, which misses the
  500 ms goal; the write-up says why and what to fix ([details](docs/perf/k6-local.md)).
- **147 backend tests + 35 extension tests**, run in CI against a real
  MySQL 8.4.

## Architecture

```mermaid
flowchart LR
  subgraph Browser
    W[React app<br/>Vite + Tailwind]
    subgraph Ext[Chrome extension]
      CS[content script<br/>reads the page only]
      OB[(outbox in<br/>chrome.storage.local)]
      SW[service worker<br/>alarms + backoff]
    end
  end
  CS --> OB --> SW
  W -- "JSON + Bearer token<br/>refresh cookie (httpOnly)" --> API
  SW -- "POST + Idempotency-Key" --> API
  subgraph Server
    API[FastAPI<br/>async SQLAlchemy]
  end
  API --> DB[(MySQL 8.4<br/>applications, status_changes,<br/>idempotency_keys, ...)]
  API -. errors .-> S[Sentry]
  API -. /metrics .-> P[Prometheus]
```

## Reliability: how a save survives a bad network

1. Each save from the extension gets a **UUID once** and goes into an **outbox** in
   `chrome.storage.local`, so it survives the browser closing.
2. The service worker sends it with `Idempotency-Key: <uuid>`. On failure it retries after
   30 s, 1 min, 2 min, 5 min, then every 15 min, with up to 20% random jitter. After 10
   failures the save goes to a "failed" list the user can retry.
3. The server writes the application and the `idempotency_keys` row **in one
   transaction**. A retry with the same key gets the stored response back
   (`Idempotent-Replayed: true`); it is never inserted twice.
4. If two requests with the same key race, the database constraint lets only one insert
   through. The loser rolls back, re-reads, and returns the winner's result. This is
   tested with `asyncio.gather`.
5. The same job saved again with a *new* key returns the existing application (200), so
   a duplicate is never an error for the user.

## Performance

- [docs/perf/dashboard-explain.md](docs/perf/dashboard-explain.md): `EXPLAIN ANALYZE`
  before and after the `(user_id, applied_at)` index, 3 runs each, on 10k seeded rows.
- [docs/perf/k6-local.md](docs/perf/k6-local.md): k6 results, with the bottleneck
  (MySQL time on the dashboard) and the next fixes.

## Design decisions

| Decision | Why | Alternative, and when it would win |
|---|---|---|
| MySQL, tested against real MySQL (not SQLite) | ENUMs, locks and constraint behaviour match production | SQLite for speed if the app used only portable SQL |
| Access token in memory, refresh token in an httpOnly cookie, rotated on every use | XSS can't read the refresh token; reusing an old one ends the whole login | Server sessions, if there were only one web client |
| Status changes only through a transitions endpoint plus a history table | Illegal moves get a 409; the timeline and funnel come from history | Free-form status edits, if nobody needed history |
| Follow-ups computed at read time | No cron job and no stale "ghosted" flag stored | A scheduled job, when reminders must be pushed (email) |
| Idempotency keys + outbox for the extension | Retries are safe by design, not by luck | Exactly-once delivery doesn't exist over HTTP; this is the standard fix |
| Rate limits in process memory (slowapi) | One instance, zero extra infrastructure | Redis, as soon as there is more than one instance |
| Vercel rewrite `/api` → Render | The refresh cookie stays first-party, so browsers don't block it | Calling the API domain directly, with `SameSite=None` cookies |

## Testing

```powershell
cd backend; python -m pytest --cov=app
```
```powershell
cd extension; npm test
```
```powershell
cd frontend; npm run lint; npm run build
```

- The backend tests run against a separate `jobhunt_test` MySQL database, migrated with
  Alembic.
- The suite covers auth, cross-user isolation (another user's row returns 404), status
  rules, the 4-query dashboard, idempotency races, rate limits and request logs.
- The extension's logic (URL rules, selectors on fixture pages, outbox, backoff) runs in
  Node with no browser.
- CI runs all three plus a Docker build ([.github/workflows/ci.yml](.github/workflows/ci.yml)).

## Run locally

Copy `.env.example` to `.env` and fill it in. Then pick one of two modes.

**A. API on your machine (hot reload):**
```powershell
docker compose up -d db
```
```powershell
cd backend; python -m alembic upgrade head; python -m uvicorn app.main:app --reload
```
```powershell
cd frontend; npm install; npm run dev
```

**B. API in Docker too:**
```powershell
docker compose -f docker-compose.yml -f docker-compose.full.yml up -d --build
```
Set `API_PORT` (for example 8002) if something already uses port 8000.

**Extension:** open `chrome://extensions`, turn on Developer mode, click **Load unpacked**,
and choose `extension/`. See [extension/README.md](extension/README.md).

Interactive API docs: http://localhost:8000/docs

## API

All routes are under `/api/v1` except the probes and `/metrics`. Errors are always
`{"error": {"code", "message"}}`.

| Method | Path | What it does |
|---|---|---|
| POST | `/auth/register`, `/auth/login` | Create an account or sign in. Returns an access token and sets the refresh cookie (login: 10/min per IP) |
| POST | `/auth/refresh`, `/auth/logout` | Rotate the refresh cookie / end the login |
| GET, PATCH | `/auth/me` | The signed-in user / change the time zone used for "today" |
| GET, POST | `/applications` | List (filter, search, pages) / create (60/min per user) |
| GET, PATCH, DELETE | `/applications/{id}` | Detail with rounds and history / edit / delete |
| POST | `/applications/{id}/transitions` | Move status (409 if not allowed) |
| POST | `/applications/{id}/follow-up` | Snooze the follow-up reminder for 7 days |
| POST | `/applications/{id}/rounds` | Add an interview round |
| GET | `/dashboard?range=7d\|30d\|90d` | KPIs, chart, funnel, platforms, follow-ups |
| POST | `/extension/applications` | Idempotent save (`Idempotency-Key` header required) |
| POST | `/extension/auth/login`, `/refresh`, `/logout` | Token login for the extension (refresh token in JSON) |
| GET, POST | `/habits` | Daily checklist tasks / add one |
| POST | `/habits/presets` | Add the 6 suggested tasks (only when the user clicks) |
| PATCH | `/habits/{id}` | Rename, re-time, reorder or archive |
| PUT | `/habits/{id}/logs/{date}` | Tick or untick a day (idempotent) |
| GET | `/checklist/week?start=` | Monday-to-Sunday grid with "done (of 7)" and streaks (gaps-and-islands SQL) |
| GET | `/healthz`, `/readyz`, `/metrics` | Liveness, readiness (DB check), Prometheus |

## What I'd do next

- Speed up the dashboard under load: cheaper follow-ups query, 30 s per-user cache, and
  more than one API worker. Then re-run k6.
- Move rate limits and idempotency-key cleanup to Redis and a scheduled job, once there is
  more than one instance.
- Coverage badge, and end-to-end tests of the extension in a real Chrome (Playwright).
- The AI resume matcher (Step 8).

## Screenshots

_TODO: add screenshots from the deployed site._
