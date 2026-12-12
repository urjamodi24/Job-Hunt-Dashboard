// Chaos test: the extension's real outbox engine (lib/sync.js) against the real API,
// with the API failing on purpose (FAULT_RATE). Proves "no duplicates, nothing lost".
//
//   1. Start an API with faults on, e.g. FAULT_RATE=0.3 (see docs/perf/chaos-outbox.md).
//   2. node scripts/chaos-outbox.js http://localhost:8001 200
//
// Time is simulated: instead of waiting 30 s / 1 min / ... for real, the clock jumps to the
// next retry time. Requests, the database and the failures are all real.
const { makeSync } = require("../lib/sync.js");
const OB = require("../lib/outbox.js");

const API = (process.argv[2] || "http://localhost:8001").replace(/\/+$/, "");
const COUNT = Number(process.argv[3] || 200);
const RESAVES = Math.round(COUNT / 10); // the user saves some jobs a second time later

async function main() {
  const email = `chaos-${Date.now()}@example.test`;
  const creds = { email, password: "chaos-test-password" };
  const reg = await fetch(`${API}/api/v1/auth/register`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(creds),
  });
  if (reg.status !== 201) throw new Error(`register failed: ${reg.status}`);
  const token = (await reg.json()).access_token;

  const stats = { requests: 0, injected503: 0, network: 0, created: 0, existing: 0, replayed: 0 };
  let state = OB.empty();
  let clock = Date.now();
  const sync = makeSync({
    load: async () => state,
    store: async (s) => void (state = s),
    async post(item) {
      stats.requests++;
      const res = await fetch(`${API}/api/v1/extension/applications`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
          "Idempotency-Key": item.id,
        },
        body: JSON.stringify({ ...item.job, status: item.status }),
      });
      const body = await res.json().catch(() => null);
      if (res.status === 503) stats.injected503++;
      if (res.headers.get("Idempotent-Replayed") === "true") stats.replayed++;
      return { status: res.status, retryAfter: res.headers.get("Retry-After"), body };
    },
    async onSaved(_item, status) {
      if (status === 201) stats.created++;
      if (status === 200) stats.existing++;
    },
    now: () => clock,
    rand: Math.random,
    makeId: () => crypto.randomUUID(),
  });

  const jobs = Array.from({ length: COUNT }, (_, i) => ({
    company: `Chaos Co ${i}`,
    role: "Backend Engineer",
    job_url: `https://www.linkedin.com/jobs/view/${9_000_000_000 + i}/?trackingId=t${i}`,
  }));
  const started = Date.now();
  for (const job of jobs) await sync.save(job, "saved");
  for (const job of jobs.slice(0, RESAVES)) await sync.save(job, "saved"); // a new key each

  let rounds = 0;
  while (state.items.length && rounds < 1000) {
    clock = Math.max(clock, OB.nextWake(state)); // jump to the next retry instead of sleeping
    await sync.drain();
    rounds++;
  }
  const seconds = ((Date.now() - started) / 1000).toFixed(1);

  // What actually landed in the database.
  const rows = [];
  for (let page = 1; ; page++) {
    const res = await fetch(`${API}/api/v1/applications?size=100&page=${page}`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    const data = await res.json();
    rows.push(...data.items);
    if (rows.length >= data.total) break;
  }
  const ids = rows.map((r) => r.job_id);
  const expected = jobs.map((j) => j.job_url.match(/view\/(\d+)/)[1]);
  const result = {
    saves_enqueued: COUNT + RESAVES,
    unique_jobs: COUNT,
    http_requests: stats.requests,
    injected_503: stats.injected503,
    created_201: stats.created,
    existing_200: stats.existing,
    replayed_responses: stats.replayed,
    rows_in_db: rows.length,
    duplicates: ids.length - new Set(ids).size,
    lost: expected.filter((id) => !ids.includes(id)).length,
    dead_lettered: state.dead.length,
    still_queued: state.items.length,
    wall_clock_seconds: Number(seconds),
  };
  console.log(JSON.stringify(result, null, 2));
  console.log(`(test user: ${email})`);
  if (result.duplicates || result.lost || result.still_queued) process.exitCode = 1;
}

main().catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
