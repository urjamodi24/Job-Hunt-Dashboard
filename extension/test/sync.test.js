// The outbox engine with an in-memory store and a fake server.
const test = require("node:test");
const assert = require("node:assert/strict");
const { makeSync } = require("../lib/sync.js");
const OB = require("../lib/outbox.js");

function harness(responses) {
  let state = OB.empty();
  let clock = 1_000;
  let ids = 0;
  const sent = [];
  const sync = makeSync({
    load: async () => state,
    store: async (s) => void (state = s),
    post: async (item) => {
      sent.push(item.id);
      const r = responses.shift() ?? { status: 201 };
      if (r.throw) throw new Error("offline");
      return { retryAfter: null, body: { id: 1 }, ...r };
    },
    now: () => clock,
    rand: () => 0,
    makeId: () => `key-${++ids}`,
  });
  return { sync, sent, get state() { return state; }, tick: (ms) => (clock += ms) };
}

const JOB = { company: "Acme", role: "BE", job_url: "https://www.linkedin.com/jobs/view/1/" };

test("a save that succeeds leaves the outbox empty", async () => {
  const h = harness([{ status: 201 }]);
  await h.sync.save(JOB, "saved");
  assert.deepEqual(h.state, OB.empty());
});

test("retries reuse the same idempotency key until it works", async () => {
  const h = harness([{ throw: true }, { status: 503 }, { status: 201 }]);
  await h.sync.save(JOB, "saved");
  assert.equal(h.state.items.length, 1);
  h.tick(30_000);
  await h.sync.drain();
  h.tick(60_000);
  await h.sync.drain();
  assert.deepEqual(h.sent, ["key-1", "key-1", "key-1"]);
  assert.equal(h.state.items.length, 0);
});

test("drain does nothing before the item is due", async () => {
  const h = harness([{ status: 503 }]);
  await h.sync.save(JOB, "saved");
  h.tick(10_000);
  await h.sync.drain();
  assert.equal(h.sent.length, 1);
});

test("two drains at once share one run (the lock)", async () => {
  const h = harness([{ status: 503 }]);
  await h.sync.save(JOB, "saved");
  h.tick(40_000);
  await Promise.all([h.sync.drain(), h.sync.drain(), h.sync.drain()]);
  assert.equal(h.sent.length, 2); // the first save + exactly one retry
});

test("401 stops the drain and keeps everything queued", async () => {
  const h = harness([{ status: 401 }]);
  await h.sync.save(JOB, "saved");
  assert.equal(h.state.items.length, 1);
  assert.equal(h.state.items[0].attempts, 0);
});

test("saves added during a drain are not lost", async () => {
  const h = harness([]);
  await Promise.all([
    h.sync.save(JOB, "saved"),
    h.sync.save({ ...JOB, job_url: "https://www.linkedin.com/jobs/view/2/" }, "saved"),
    h.sync.save({ ...JOB, job_url: "https://www.linkedin.com/jobs/view/3/" }, "saved"),
  ]);
  await h.sync.drain();
  assert.equal(new Set(h.sent).size, 3);
  assert.equal(h.state.items.length, 0);
});
