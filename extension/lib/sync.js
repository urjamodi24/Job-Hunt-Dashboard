// The outbox engine: queue a save, then drain the queue. Chrome-free on purpose: storage,
// HTTP and the clock are passed in, so the same code runs in background.js, in Node unit
// tests and in the chaos test against the real API (scripts/chaos-outbox.js).
(function (root) {
  const OB = typeof module !== "undefined" && module.exports ? require("./outbox.js") : root.JH.outbox;

  // deps: {
  //   load(): Promise<state>, store(state): Promise<void>   (outbox persistence)
  //   post(item): Promise<{ status, retryAfter, body }>    (status 0 = network error)
  //   onSaved(item, status, body): Promise<void>           (optional)
  //   now(): number, rand(): number, makeId(): string
  // }
  function makeSync(deps) {
    const onSaved = deps.onSaved || (async () => {});

    // Every outbox change runs one at a time, so a new save and a drain in progress
    // can't overwrite each other's update (read-modify-write races).
    let chain = Promise.resolve();
    function mutate(fn) {
      const run = chain.then(async () => {
        const next = fn(await deps.load());
        await deps.store(next);
        return next;
      });
      chain = run.catch(() => {});
      return run;
    }

    // Only one drain at a time (a lock). A second caller gets the running drain's promise.
    let draining = null;
    function drain() {
      draining ??= doDrain().finally(() => (draining = null));
      return draining;
    }

    async function doDrain() {
      for (const item of OB.due(await deps.load(), deps.now())) {
        let res = { status: 0, retryAfter: null, body: null };
        try {
          res = await deps.post(item); // sends item.id as the Idempotency-Key
        } catch {
          // offline, DNS failure, connection reset: status stays 0 -> retry later
        }
        const outcome = OB.classify(res.status);
        const now = deps.now();
        if (outcome === "ok") await onSaved(item, res.status, res.body);
        await mutate((s) =>
          OB.applyResult(s, item.id, outcome, {
            now,
            rand: deps.rand,
            retryAfterMs: OB.parseRetryAfter(res.retryAfter, now),
            error: res.body?.error?.code || (res.status ? String(res.status) : "network"),
          }),
        );
        if (outcome === "auth" || outcome === "slow_down") break; // signed out / server busy
      }
    }

    // Queue a save (its UUID is made here, once) and try to send it straight away.
    async function save(job, status) {
      let queued = OB.createItem(job, status, deps.now(), deps.makeId);
      await mutate((s) => {
        const r = OB.enqueue(s, queued);
        queued = r.item;
        return r.state;
      });
      await drain();
      return queued;
    }

    return { save, drain, mutate };
  }

  const api = { makeSync };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.JH = Object.assign(root.JH || {}, api);
})(globalThis);
