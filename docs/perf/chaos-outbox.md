# Chaos test: extension outbox vs. a failing API

**Question:** when the network or the API fails in the middle of a save, does the
extension ever create a duplicate or lose a save?

**Setup (local laptop, not production):**
- API: `uvicorn` on port 8001 with `FAULT_RATE=0.3`, against the `jobhunt_test` MySQL
  database in Docker. For 30% of `POST /api/v1/extension/applications` requests:
  - half get a 503 **before** anything is saved;
  - half are **saved and committed, then answered with a 503**. This is the hard case:
    the client thinks the save failed, but it went through.
- Client: `extension/scripts/chaos-outbox.js`, which runs the extension's real outbox
  engine (`lib/sync.js`, `lib/outbox.js`, `lib/backoff.js`). Each save gets a UUID once,
  and that UUID is sent as `Idempotency-Key` on every retry.
- Load: 200 different LinkedIn jobs (URLs with tracking parameters), then 20 of them saved
  a second time as new user actions (new keys).
- Time is simulated: the clock jumps to the next retry time instead of really waiting
  30 s / 1 min / 2 min. HTTP requests, the database and the failures are all real.

**How to run it**

```powershell
cd backend
$env:DATABASE_URL = "<your TEST_DATABASE_URL>"; $env:FAULT_RATE = "0.3"
python -m uvicorn app.main:app --port 8001
```
```powershell
cd extension
node scripts/chaos-outbox.js http://localhost:8001 200
```

## Results (3 runs, 2026-12-12)

| Run | Requests | Injected 503s | Created (201) | Already saved (200) | Replayed responses | Rows in DB | Duplicates | Lost |
|---|---|---|---|---|---|---|---|---|
| 1 | 299 | 86 | 200 | 13 | 35 | 200 | **0** | **0** |
| 2 | 291 | 76 | 200 | 15 | 38 | 200 | **0** | **0** |
| 3 | 294 | 84 | 200 | 10 | 39 | 200 | **0** | **0** |

Nothing was dead-lettered and nothing was left in the queue in any run. Each run took
about 5 s of real time.

**How to read it**
- **Replayed responses (35–39 per run):** the save was committed but the client never
  saw the answer. It retried with the same key, and the server returned the stored answer
  (`Idempotent-Replayed: true`) instead of inserting again. Without the key, each of
  these would have been a duplicate row, or a 409 the client couldn't make sense of.
- **Already saved (10–15 instead of 20):** some second saves were made while the first
  save of the same job was still waiting in the outbox. The outbox merges a save that is
  already queued (same job, same status), so only one request is sent for both.
- **Lost = 0** means every one of the 200 jobs is in the database. **Duplicates = 0**
  means no job id appears twice.

**Not covered:** a real Chrome service worker being killed mid-drain, and real
`chrome.alarms` timing. The engine is the same code, but those parts need a manual test in
Chrome.
