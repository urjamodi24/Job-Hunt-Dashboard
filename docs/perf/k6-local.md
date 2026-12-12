# k6 load test: local laptop, Docker, not production

These numbers come from one laptop running everything at once. They show how the code
behaves under concurrent load and where it slows down. They are **not** a promise about the
deployed site (Render free plan + TiDB Cloud), which will have different numbers.

**Machine:** AMD Ryzen 5 4600H (6 cores / 12 threads), 7.4 GB RAM, Windows 11, Docker
Desktop (WSL 2) with 12 CPUs and 3.5 GB RAM for the VM.

**Setup (2026-12-12):**
- API: the production Docker image (`backend/Dockerfile`), 1 uvicorn process, on the
  Compose network, using the `jobhunt_test` database. Rate limits **on** (the default).
- Database: MySQL 8.4 in Docker (the dev container), at migration head.
- k6: the `grafana/k6` Docker image on the same network, so no host networking is involved.
- Scripts: `loadtest/dashboard.js` and `loadtest/create.js`. Each runs 50 virtual users for
  2 minutes, with 1 s of think time between requests.
- Seeded data: one user with 10,000 applications and 16,294 status changes
  (`scripts/seed.py`). Deleted after the run.

## GET /api/v1/dashboard?range=30d: all 50 users on the 10k-row account

| Metric | Result |
|---|---|
| Requests | 4,419 (36.3 req/s) |
| Errors | 0.00% |
| Latency avg / median | 364 ms / 244 ms |
| p90 / **p95** / max | 856 ms / **1.06 s** / 1.71 s |
| Threshold p95 < 500 ms | ✗ **failed** |
| Server-side query time (from `/metrics`) | 308 ms average (1,361 s total over 4,418 requests) |

**Reading:** almost all of the time is spent in the database (308 ms of the 364 ms
average). 50 users loading the same 10k-row dashboard about once a second keeps MySQL
busy, and requests queue up. One user would never generate this load on their own; it's a
stress test. Next steps, in order of value:
1. Make the follow-ups query (Q4, the slowest in `docs/perf/dashboard-explain.md`) cheaper.
2. Cache the dashboard per user for ~30 s.
3. Run more than one API process.

## POST /api/v1/applications: 50 separate users

| Metric | Result |
|---|---|
| Requests | 5,659 (42.4 req/s), including 50 sign-ups in setup |
| Errors | 0.00% |
| 429 rate-limited | 0 (each user stays under 60/min) |
| Latency avg / median | 77 ms / 21 ms |
| p90 / **p95** / max | 174 ms / **377 ms** / 1.9 s |
| Threshold p95 < 500 ms | ✓ passed |

Each user stayed under the 60 saves/minute limit, so this measures the normal path.
The tests check the limit itself: `tests/test_observability.py`, where the 61st save in a
minute gets a 429 with `Retry-After`.

## Re-run

See `loadtest/README.md`.
