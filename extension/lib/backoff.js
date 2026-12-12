// Retry delays for the outbox: 30 s, 1 min, 2 min, 5 min, then every 15 min.
// Jitter adds up to 20% at random, so many saves that failed together don't all retry
// in the same second (a "thundering herd" against a server that is just recovering).
(function (root) {
  const SCHEDULE_MS = [30_000, 60_000, 120_000, 300_000];
  const CAP_MS = 900_000;
  const JITTER = 0.2;
  const MAX_ATTEMPTS = 10; // after this many failures the save goes to the dead-letter list

  // attempt = how many tries have failed so far (1 after the first failure).
  // rand is injectable so tests get exact numbers.
  function delayFor(attempt, rand = Math.random) {
    const base = SCHEDULE_MS[attempt - 1] ?? CAP_MS;
    return Math.round(base * (1 + JITTER * rand()));
  }

  const api = { delayFor, SCHEDULE_MS, CAP_MS, JITTER, MAX_ATTEMPTS };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.JH = Object.assign(root.JH || {}, api);
})(globalThis);
