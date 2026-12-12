const test = require("node:test");
const assert = require("node:assert/strict");
const ob = require("../lib/outbox.js");
const { delayFor, MAX_ATTEMPTS } = require("../lib/backoff.js");

const JOB = { company: "Acme", role: "BE", job_url: "https://www.linkedin.com/jobs/view/1/" };
let n = 0;
const makeId = () => `id-${++n}`;
const zero = () => 0;

test("backoff schedule: 30s, 1m, 2m, 5m, then 15m", () => {
  assert.deepEqual([1, 2, 3, 4, 5, 9].map((a) => delayFor(a, zero)), [30e3, 60e3, 120e3, 300e3, 900e3, 900e3]);
});

test("jitter adds at most 20%", () => {
  assert.equal(delayFor(1, () => 1), 36_000); // the largest possible: 30 s + 20%
  for (let i = 0; i < 100; i++) {
    const d = delayFor(2);
    assert.ok(d >= 60e3 && d <= 72e3, String(d));
  }
});

test("the UUID is made once; a double save reuses the queued item", () => {
  let s = ob.empty();
  const first = ob.createItem(JOB, "saved", 0, makeId);
  ({ state: s } = ob.enqueue(s, first));
  const second = ob.enqueue(s, ob.createItem(JOB, "saved", 5, makeId));
  assert.equal(second.item.id, first.id);
  assert.equal(second.state.items.length, 1);
  // "applied" is a different save (it upgrades the job), so it's queued separately.
  assert.equal(ob.enqueue(s, ob.createItem(JOB, "applied", 5, makeId)).state.items.length, 2);
});

test("classify HTTP results", () => {
  assert.deepEqual(
    [200, 201, 401, 429, 0, 408, 500, 503, 400, 404, 422].map(ob.classify),
    ["ok", "ok", "auth", "slow_down", "retry", "retry", "retry", "retry", "drop", "drop", "drop"],
  );
});

test("success removes the item", () => {
  const item = ob.createItem(JOB, "saved", 0, makeId);
  const s = ob.applyResult({ items: [item], dead: [] }, item.id, "ok", { now: 1 });
  assert.deepEqual(s, { items: [], dead: [] });
});

test("failures back off and dead-letter after 10 tries", () => {
  const item = ob.createItem(JOB, "saved", 0, makeId);
  let s = { items: [item], dead: [] };
  let now = 0;
  for (let i = 1; i < MAX_ATTEMPTS; i++) {
    s = ob.applyResult(s, item.id, "retry", { now, rand: zero, error: "503" });
    assert.equal(s.items[0].attempts, i);
    assert.equal(s.items[0].nextAt, now + delayFor(i, zero));
    assert.deepEqual(ob.due(s, now), []); // not due before its time
    now = s.items[0].nextAt;
    assert.equal(ob.due(s, now).length, 1);
  }
  s = ob.applyResult(s, item.id, "retry", { now, rand: zero, error: "503" });
  assert.equal(s.items.length, 0);
  assert.equal(s.dead.length, 1);
  assert.equal(s.dead[0].attempts, MAX_ATTEMPTS);
  assert.equal(s.dead[0].id, item.id); // same key kept, so it can be retried by hand later
});

test("429 waits for Retry-After without using up an attempt", () => {
  const item = ob.createItem(JOB, "saved", 0, makeId);
  const s = ob.applyResult({ items: [item], dead: [] }, item.id, "slow_down", { now: 1000, retryAfterMs: 7000 });
  assert.equal(s.items[0].attempts, 0);
  assert.equal(s.items[0].nextAt, 8000);
});

test("401 keeps the item untouched; other 4xx goes straight to dead-letter", () => {
  const item = ob.createItem(JOB, "saved", 0, makeId);
  const start = { items: [item], dead: [] };
  assert.equal(ob.applyResult(start, item.id, "auth", { now: 1 }), start);
  const s = ob.applyResult(start, item.id, "drop", { now: 1, error: "422" });
  assert.equal(s.dead[0].lastError, "422");
});

test("nextWake is the earliest nextAt", () => {
  assert.equal(ob.nextWake(ob.empty()), null);
  const a = { ...ob.createItem(JOB, "saved", 0, makeId), nextAt: 500 };
  const b = { ...ob.createItem(JOB, "applied", 0, makeId), nextAt: 200 };
  assert.equal(ob.nextWake({ items: [a, b], dead: [] }), 200);
});

test("parseRetryAfter handles seconds and HTTP dates", () => {
  assert.equal(ob.parseRetryAfter("30", 0), 30_000);
  const now = Date.parse("2026-12-12T10:00:00Z");
  assert.equal(ob.parseRetryAfter("Sat, 12 Dec 2026 10:00:10 GMT", now), 10_000);
  assert.equal(ob.parseRetryAfter(null, now), null);
  assert.equal(ob.parseRetryAfter("soon", now), null);
});
