# Job Hunt Dashboard: Chrome extension

Manifest V3, plain JavaScript, no build step.

- **Save this job** on a LinkedIn or Naukri job page (popup button or **Ctrl+Shift+S**).
- **Auto-detect "applied":** when the Easy Apply "application sent" modal or Naukri's
  "Applied" state appears while the page is open, the job is saved as applied.
- **Offline-safe:** every save goes to an outbox in `chrome.storage.local` with a UUID made
  once. `chrome.alarms` retries after 30 s, 1 min, 2 min, 5 min, then every 15 min (+0–20%
  jitter), and after 10 failures the save moves to a "failed" list. The badge shows how
  many saves are waiting.
- **Tokens:** the refresh token is in `chrome.storage.local`, the access token in
  `chrome.storage.session` (memory only). A 401 triggers one refresh, then one replay.

| File | What it does |
|---|---|
| `sites/linkedin.js`, `sites/naukri.js` | CSS selectors per site. Edit these when a site changes its HTML. |
| `lib/detect.js` | Reads company, role and job id from the page, and detects the "applied" confirmation |
| `lib/urls.js` | URL clean-up (same rules as `backend/app/services/job_urls.py`) |
| `lib/outbox.js`, `lib/backoff.js`, `lib/sync.js` | Outbox rules and the drain engine, with no Chrome APIs, so Node can test them |
| `background.js` | Service worker: storage, HTTP, alarms, badge, keyboard command |
| `content.js` | Reads the page only. It never clicks or submits anything. |
| `popup.*` | 320×480 popup with 5 views: signed out, job found, already saved, queued offline, not a job page |

## Load it in Chrome

1. Start the API (`python -m uvicorn app.main:app --reload` in `backend/`).
2. Open `chrome://extensions`, turn on **Developer mode**, click **Load unpacked**, and
   choose this `extension/` folder.
3. Click the extension icon and sign in with your dashboard account.
4. Open a LinkedIn job and click **Save this job**.

The API URL defaults to `http://localhost:8000`. To use a deployed API, change it under
⚙ Settings in the popup; Chrome asks for permission to reach that host once.

## Tests

```powershell
npm install
```
```powershell
npm test
```

The unit tests run against hand-written HTML fixtures in `test/fixtures/` that mimic each
site's structure. The chaos test (`scripts/chaos-outbox.js`) is described in
`docs/perf/chaos-outbox.md`.
