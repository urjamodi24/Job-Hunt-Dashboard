# Job Hunt Dashboard roadmap

One React page backed by a FastAPI + MySQL API, plus a Chrome extension that saves applications offline-safely. The order builds the engineering spine first (tests, CI, migrations, user_id), then the one deep system (the extension's offline-safe saves), then polish. Product extras come last. Numbers like [p95: __ ms] stay placeholders until measured. Each step from 1 onward ends with a deploy. Tick boxes as you finish.

Online copy: https://claude.ai/artifact/JRtkLYErzXvvKpreyAemkN

## Stack
- FastAPI, async SQLAlchemy 2.0 + aiomysql, Pydantic, MySQL 8.4
- React (Vite) + Recharts
- Docker: MySQL in docker-compose locally; API shipped as a Docker image from Step 1; managed MySQL in production
- Free host (Fly.io, Railway or Render), GitHub repo
- Config and secrets in `.env`; only `.env.example` is committed
- Quality: pytest + ruff, GitHub Actions CI, Alembic migrations (from Step 0)

## Step 0: Environment setup + CI skeleton (in progress)

Install first (Windows 11; Git, Node and npm are already installed):

- [x] Python 3.12 from python.org, with "Add python.exe to PATH" ticked; turn off the python App execution aliases
- [x] Docker Desktop with WSL 2, started until it shows "Engine running"
- [x] Check in a new terminal: `python --version`, `pip --version`, `docker --version`, `docker compose version`
- [x] `git init` in the Job Hunt Dashboard folder

Then build:

- [x] Folder layout: `backend/app/`, `frontend/`, `.env`, `.env.example`, `.gitignore`
- [x] `docker-compose.yml` running MySQL 8.4 on host port 3307, healthcheck, named volume
- [x] `config.py` reading `.env` with pydantic-settings
- [x] FastAPI skeleton with `/healthz` (no dependencies)
- [x] pytest + pytest-asyncio + httpx, and ruff for linting; first test for `/healthz`
- [x] Alembic with the async template (`alembic init -t async`); replaces `db/init/schema.sql`
- [x] GitHub Actions `ci.yml`: ruff, pytest against a `mysql:8.4` service, `alembic upgrade head`
- [x] Pushed to GitHub with a green CI check, `.env` not committed
- [ ] Answer the Step 0 questions

No deploy in this step.

## Step 1: Applications (with `user_id` from day one)

- [x] `db.py`: one async engine per process (created in lifespan), `async_sessionmaker(expire_on_commit=False)`, `get_session` dependency, `pool_pre_ping`
- [x] Applications table as an Alembic revision, with `user_id` already on it
- [x] `get_current_user` stub that returns user 1 (Step 2 replaces the stub, not the schema)
- [x] Pydantic models and CRUD endpoints, every query scoped by `user_id`
- [x] Saved jobs: `saved` status, `not_applied_reason`, nullable `applied_date`; rule: `applied_date` is set if and only if status is not `saved`
- [x] Status changes through `POST /applications/{id}/transitions` with an allowed-transitions map ("Mark as applied" uses it)
- [x] `interview_rounds` table: application, round type, scheduled at, questions, feedback
- [x] `/readyz` runs `SELECT 1` with a 1 s timeout
- [x] React (Vite) list page with a status filter, including "Saved"
- [x] Tests for CRUD, transitions and the saved rule
- [x] Multi-stage Dockerfile, built in CI
- [ ] DEPLOY: API image + managed MySQL + frontend

## Step 2: Auth (login and private data)

- [x] Users table; bcrypt password hashing
- [x] 15-minute access JWT + opaque refresh tokens stored hashed, rotated on each refresh, reuse revokes the token family
- [x] `POST /auth/register`, `/auth/login`, `/auth/refresh`, `/auth/logout`, `GET /auth/me`
- [x] Replace the user-1 stub; test that user B gets 404 on user A's application
- [x] React login page and protected routes; refresh token in an httpOnly cookie
- [ ] CORS explicit allow-list (dashboard + extension origin), never `*`
- [ ] DEPLOY

## Step 3: GET /dashboard + follow-up reminders

- [x] `seed.py` with Faker generating [10k] applications
- [x] One endpoint, four aggregate queries (by status, by platform, date range, follow-ups), max 4 queries enforced by a test
- [x] Composite indexes `(user_id, status)` and `(user_id, applied_date)`; `EXPLAIN ANALYZE` before and after saved in `docs/perf/`
- [x] Follow-up reminder: computed when the dashboard is read (applied/screening with no status change in 7+ days, or follow_up_on due); `ghosted` is never stored
- [x] Applications-by-status chart (Recharts) and follow-ups card
- [ ] DEPLOY

## Step 4: Chrome extension with offline-safe saves

- [ ] Manifest V3 extension; popup with login, "Logged in as", today's count, open dashboard (built in `extension/`; needs a manual check in Chrome)
- [ ] Tokens: refresh token in `chrome.storage.local`, access token in `chrome.storage.session`
- [ ] LinkedIn Easy Apply detection from the page DOM only, selectors in a config file per site
- [ ] One-click "Add this job" manual button as a fallback
- [ ] Outbox in `chrome.storage.local`: a UUID per save, drained by `chrome.alarms` with exponential backoff + jitter, dead-letter after 10 tries
- [x] Server: `Idempotency-Key` header and `idempotency_keys` table written in the same transaction as the insert; same key replays the stored response
- [x] Unique `(user_id, platform, job_id)`; a duplicate from the extension returns 200 with the existing application (never an error for the user); URLs normalised
- [x] Tests: retry with the same key returns the same row; two concurrent retries create 1 row
- [x] Chaos test with injected failures: [220] saves, [0] duplicates, [0] lost (3 local runs, see docs/perf/chaos-outbox.md)
- [ ] Then Naukri: a second selector config file
- [ ] DEPLOY the API; load the extension unpacked

## Step 5: Observability, rate limits and load test

- [x] structlog JSON logs with request IDs (the extension sends its own `X-Request-ID`)
- [ ] Sentry error tracking (wired in; turns on when `SENTRY_DSN` is set, which needs a Sentry account)
- [x] `/metrics` with counters such as `extension_saves_total{result}`
- [x] Rate limits: `POST /applications` 60/min per user, return 429 + `Retry-After`; the extension honours it
- [x] k6 load test (local laptop, Docker, 50 VUs): `/dashboard` p95 [1060 ms] at [36] req/s (fails the 500 ms goal); `POST /applications` p95 [377 ms] at [42] req/s. See docs/perf/k6-local.md
- [ ] DEPLOY

## Step 6: Polish

- [x] `docker-compose.full.yml`: API + MySQL in one command (DB host is `db`, `depends_on: service_healthy`)
- [x] Architecture diagram: extension outbox -> API -> MySQL, with Sentry and metrics
- [ ] README: CI and coverage badges, one-line pitch, live demo, highlights with measured numbers, reliability and performance sections, decisions, testing, run locally, screenshots at the bottom (written; still needs the live demo link, screenshots and a coverage badge)
- [x] OpenAPI polish: response models, examples, tags
- [ ] Final deploy check

## Step 7: Daily checklist with reminders

Habits and the daily checklist are one feature on the habits and habit_logs tables.

- [x] Habits (tasks) with `time_estimate` and `sort_order`; habit_logs with unique `(habit_id, log_date)`
- [x] Weekly grid page: task, time, "done (of 7)", Mon to Sun checkboxes; `GET /checklist/week`
- [x] Seed your tasks: DSA 2 problems, this week's topic, apply to 5 to 10 jobs, ask 2 people for referrals, speak out loud, revise yesterday's notes (one "Add the 6 suggested tasks" button)
- [x] Streaks in SQL (gaps-and-islands with `ROW_NUMBER()`); decide the timezone of "today" (per user, default Asia/Kolkata)
- [ ] Daily reminder via the extension's `chrome.alarms` (no email reminder) (built, default 8 PM; needs a check in Chrome)
- [ ] DEPLOY

## Step 8: AI resume matcher (after LeetCode prep is on track)

- [ ] The LLM only extracts skills from the resume and job description into a Pydantic schema
- [ ] The match score is deterministic: weighted overlap of required vs present skills, with a synonym table
- [ ] Eval set: [__] hand-labelled resume/job pairs in `ai/eval/pairs.jsonl`, `run_eval.py` in CI; track Spearman rho [__] and extraction precision/recall
- [ ] Cache results by `sha256(resume + jd + prompt_version)`; cap calls at [__] per user per day
- [ ] Show the result on the application detail page
- [ ] DEPLOY

## Optional (only if you want them for yourself)

- [ ] Links: one small table for quick links, no search
- [ ] Expenses: DECIMAL money, "spent this month"
- [ ] CSV export with `StreamingResponse`, only if it takes 30 minutes

Dropped: more job sites (Indeed, Internshala, Wellfound), Kanban, dark mode, Gmail API and email reminders.

## Decisions (interview answers)

| Decision | Alternative considered | Why | Trade-off / when I'd change it |
| --- | --- | --- | --- |
| Async SQLAlchemy 2.0 + aiomysql | Sync SQLAlchemy in a threadpool | Non-blocking I/O fits FastAPI; typed models | No lazy loading in async; sync if CPU-bound |
| Alembic migrations from Step 0 | `schema.sql` in `db/init` | Every schema change is versioned and tested in CI | Extra tool to learn |
| `user_id` on every table from Step 1 | Add it when auth arrives | Auth replaces a stub, not the schema | Hard-coded user 1 until Step 2 |
| Managed MySQL in production | MySQL container on the host | Backups and upgrades handled | Vendor lock-in, free-tier connection limits |
| MySQL in Docker locally | Local install | One command to start or reset; version pinned | Needs Docker Desktop + WSL 2 on Windows |
| Idempotency keys in MySQL | Redis with a TTL | One datastore, same transaction as the insert | Move to Redis if writes outgrow one primary |
| Rotating hashed refresh tokens | Long-lived JWT only | Revocation and theft detection | Extra table and a DB hit per refresh |
| Deterministic match score over LLM extraction | Ask the LLM for a score | Reproducible, testable, cheap to cache | Misses nuance an LLM might catch |
| Secrets in `.env` via pydantic-settings | Plain `os.getenv` | Out of Git; missing values fail at startup | None at this size |
| One repo: `backend/`, `frontend/`, `extension/` | Separate repos | One person, one CI, atomic changes | Split if teams split |
