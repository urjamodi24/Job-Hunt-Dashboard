// The outbox: saves wait here (in chrome.storage.local) until the API confirms them.
// Pure functions only: they take a state and return a new one, so Node tests can check
// every rule without Chrome. background.js does the storage, network and alarms.
//
// state = { items: [...], dead: [...] }
// item  = { id, job, status, attempts, nextAt, createdAt, lastError }
//   id is a UUID made ONCE when the save is created. It's sent as the Idempotency-Key on
//   every retry, so the server can tell "same save again" from "a new save".
(function (root) {
  const backoff = typeof module !== "undefined" && module.exports ? require("./backoff.js") : root.JH;

  function empty() {
    return { items: [], dead: [] };
  }

  function createItem(job, status, now, makeId) {
    return { id: makeId(), job, status, attempts: 0, nextAt: now, createdAt: now, lastError: null };
  }

  // Adds the item unless the same job + status is already waiting (a double click, or the
  // keyboard shortcut plus the button). Returns { state, item } with the item that's queued.
  function enqueue(state, item) {
    const same = state.items.find((i) => i.job.job_url === item.job.job_url && i.status === item.status);
    if (same) return { state, item: same };
    return { state: { ...state, items: [...state.items, item] }, item };
  }

  function due(state, now) {
    return state.items.filter((i) => i.nextAt <= now).sort((a, b) => a.createdAt - b.createdAt);
  }

  // What to do with an HTTP status (0 = network error / no response).
  function classify(httpStatus) {
    if (httpStatus >= 200 && httpStatus < 300) return "ok";
    if (httpStatus === 401) return "auth"; // keep it; it's sent after the next sign-in
    if (httpStatus === 429) return "slow_down";
    if (httpStatus === 0 || httpStatus === 408 || httpStatus >= 500) return "retry";
    return "drop"; // other 4xx: the request itself is wrong, retrying can't fix it
  }

  // opts: { now, rand, retryAfterMs, error }
  function applyResult(state, id, outcome, opts) {
    const item = state.items.find((i) => i.id === id);
    if (!item) return state;
    const others = state.items.filter((i) => i.id !== id);
    const error = opts.error ?? null;

    if (outcome === "ok") return { ...state, items: others };
    if (outcome === "auth") return state;
    if (outcome === "drop") {
      return { items: others, dead: [...state.dead, { ...item, lastError: error, deadAt: opts.now }] };
    }
    if (outcome === "slow_down") {
      // The server asked us to wait (429 Retry-After). Not a failure, so attempts don't grow.
      const wait = opts.retryAfterMs ?? backoff.delayFor(Math.max(item.attempts, 1), opts.rand);
      return { ...state, items: [...others, { ...item, nextAt: opts.now + wait, lastError: error }] };
    }
    const attempts = item.attempts + 1;
    if (attempts >= backoff.MAX_ATTEMPTS) {
      return { items: others, dead: [...state.dead, { ...item, attempts, lastError: error, deadAt: opts.now }] };
    }
    const nextAt = opts.now + backoff.delayFor(attempts, opts.rand);
    return { ...state, items: [...others, { ...item, attempts, nextAt, lastError: error }] };
  }

  // When the alarm should fire next, or null if nothing is waiting.
  function nextWake(state) {
    if (!state.items.length) return null;
    return Math.min(...state.items.map((i) => i.nextAt));
  }

  // "Retry-After: 30" (seconds) or an HTTP date -> milliseconds, or null.
  function parseRetryAfter(value, now) {
    if (!value) return null;
    if (/^\d+$/.test(value.trim())) return Number(value.trim()) * 1000;
    const at = Date.parse(value);
    return Number.isNaN(at) ? null : Math.max(0, at - now);
  }

  const api = { empty, createItem, enqueue, due, classify, applyResult, nextWake, parseRetryAfter };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.JH = Object.assign(root.JH || {}, { outbox: api });
})(globalThis);
