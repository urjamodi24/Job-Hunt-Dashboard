# Deploying the Job Hunt Dashboard (free tiers)

| Piece | Host | Why |
|---|---|---|
| MySQL database | TiDB Cloud Starter | Free, MySQL-compatible, managed. Requires TLS. |
| FastAPI API | Render (free web service) | Builds `backend/Dockerfile` from GitHub. |
| React frontend | Vercel (free) | Static hosting + a rewrite that proxies `/api` to Render. |

**Why the proxy:** the browser only ever talks to the Vercel domain. Vercel forwards
`/api/*` to Render. So the refresh cookie is a first-party cookie, and Chrome's
third-party-cookie blocking can't log you out. CORS isn't involved for browser calls.

**Free-tier catch:** Render's free service sleeps after 15 minutes without traffic. The
first request after that waits for a cold start (about a minute). Open the site once before
a demo.

Do the steps in order: database → API → frontend → connect them.

---

## 1. Database: TiDB Cloud Starter

1. Go to https://tidbcloud.com and sign up (GitHub or Google sign-in is fine).
2. **Create Cluster** → choose **Starter** (free).
3. Region: pick **AWS Singapore (ap-southeast-1)**. Render's free plan runs in Singapore, and
   keeping the API and DB in the same region saves a round trip on every query. (Mumbai is
   closer to you, but the API would then cross regions on every query.)
4. Name it `jobhunt` → **Create**. Wait until it shows *Available*.
5. Open the cluster → **Connect** (top right).
   - Connect With: **General** (or "SQLAlchemy" if listed).
   - Click **Generate Password**, and copy it straight into your password manager.
     TiDB shows it only once.
   - Note the **Host** (like `gateway01.ap-southeast-1.prod.aws.tidbcloud.com`), the **Port**
     (`4000`) and the **User** (like `abc123XYZ.root`).
6. Create the database: in the cluster, open **SQL Editor** and run:
   ```sql
   CREATE DATABASE jobhunt;
   ```
7. Build the URL our app needs. Use the `mysql+aiomysql://` driver prefix and leave off any
   `?ssl...` query part, because TLS is switched on by `DB_SSL=true`:
   ```
   mysql+aiomysql://<USER>:<PASSWORD>@<HOST>:4000/jobhunt
   ```
   If the password contains `@ : / ? # %`, URL-encode it first:
   ```powershell
   python -c "import urllib.parse; print(urllib.parse.quote(input('password: '), safe=''))"
   ```
   Keep this URL private. It goes into Render only, never into Git.

---

## 2. API: Render

1. Go to https://render.com and sign up with GitHub.
2. **New +** → **Blueprint** → connect the repo `urjamodi24/Job-Hunt-Dashboard`.
   Render reads `render.yaml` and proposes the `jobhunt-api` web service.
3. Render asks for the values marked `sync: false`:
   - `DATABASE_URL`: the URL from step 1.7.
   - `JWT_SECRET`: a fresh random value. Don't reuse your local one:
     ```powershell
     python -c "import secrets; print(secrets.token_urlsafe(48))"
     ```
   - `CORS_ORIGINS`: put `http://localhost:5173` for now. You change it in step 4.
   - `APP_ENV`, `COOKIE_SECURE=true` and `DB_SSL=true` come from `render.yaml` already.
4. **Apply**. The first build takes a few minutes. In **Logs** you should see Alembic
   running the 3 migrations, then `Uvicorn running on http://0.0.0.0:...`.
5. Copy the service URL, like `https://jobhunt-api.onrender.com`.
6. Test it in the browser:
   - `https://<your-api>.onrender.com/healthz` → `{"status":"ok","env":"production"}`
   - `https://<your-api>.onrender.com/readyz` → `{"status":"ready"}`, which means the database
     is reachable over TLS.

If `/readyz` fails, check `DATABASE_URL` (the user includes the `.root` part, the port is
4000, and special characters in the password are URL-encoded) and that `DB_SSL` is `true`.

---

## 3. Frontend: Vercel

1. In the repo, edit `frontend/vercel.json` and replace `RENDER_API_HOST` with your API's
   host, without `https://` and without a trailing slash, e.g. `jobhunt-api.onrender.com`.
   Commit and push:
   ```powershell
   git add frontend/vercel.json
   ```
   ```powershell
   git commit -m "Point Vercel rewrite at the Render API"
   ```
   ```powershell
   git push origin master
   ```
2. Go to https://vercel.com and sign up with GitHub.
3. **Add New…** → **Project** → import `urjamodi24/Job-Hunt-Dashboard`.
4. **Root Directory**: click **Edit** and choose `frontend`. Vercel detects **Vite**.
   Build command `npm run build`, output `dist` (the defaults).
5. Environment variables: **add none**. Leaving `VITE_API_URL` unset makes the app call
   same-origin `/api/v1`, which the rewrite forwards to Render.
6. **Deploy**. Copy the URL, like `https://job-hunt-dashboard-xyz.vercel.app`.

---

## 4. Connect them

1. Render → `jobhunt-api` → **Environment** → set `CORS_ORIGINS` to your Vercel URL
   (no trailing slash). **Save**, and Render redeploys.
   (Browser calls go through the Vercel proxy, so CORS rarely matters. Keeping the
   allow-list tight means no other site can call the API with your cookies.)

---

## 5. Smoke test on the live URL

Open the Vercel URL. If the API was asleep, the first load can take about a minute.

1. You land on the sign-in page. **Register** a new account.
2. Reload the page. You should still be signed in (the refresh cookie works).
3. **Applications** → **Add** a job → open it → mark it **Applied**.
4. **Today** shows the application in the KPIs and the chart.
5. **Sign out**, then open `/dashboard`. You should be sent back to sign-in.
6. DevTools → Application → Cookies: the refresh cookie belongs to the **vercel.app**
   domain, with HttpOnly and Secure ticked.

Then tick the Deploy boxes in `ROADMAP.md`.

## Redeploys

- Push to `master`: Render and Vercel both rebuild automatically. Render runs
  `alembic upgrade head` before starting, so new migrations apply on deploy.
- Secrets live only in the Render dashboard. `.env` stays on your laptop.

## Notes on TiDB compatibility (checked against our migrations)

- **Fine on TiDB:** no triggers, stored procedures or CHECK constraints in our migrations.
  ENUM columns, foreign keys with `ON DELETE CASCADE` (enforced since TiDB v6.6), composite
  indexes, `COUNT(*) OVER ()` and `SELECT … FOR UPDATE` are all supported.
- **One thing to know: AUTO_INCREMENT order.** TiDB gives out AUTO_INCREMENT ids in cached
  batches per server, so ids are unique but not always in insert order. Our status history
  is ordered by `status_changes.id`. With a single user clicking, this is very unlikely to
  show up. If it ever does, order the history by `(changed_at, id)` instead.
- **Demo user:** the first migration inserts user id 1 (`demo@local`) with the hash `!`.
  Nobody can log in as it, because `!` is not a bcrypt hash and `verify_password` returns
  False.
- **TLS on Windows:** `DB_SSL=true` works in Docker and on Render (Linux). On Windows,
  Python's default asyncio loop can't upgrade a MySQL connection to TLS, and you get
  `[WinError 87] The parameter is incorrect`. Keep `DB_SSL=false` for local Docker MySQL. To
  reach TiDB from your laptop, run the API in Docker.
