// Service worker: tokens, the API, and the outbox that makes saves survive being offline.
importScripts("lib/urls.js", "lib/backoff.js", "lib/outbox.js", "lib/sync.js", "lib/reminder.js");
const OB = self.JH.outbox;

const DEFAULTS = { apiBase: "http://localhost:8000", appUrl: "http://localhost:5173" };
const local = chrome.storage.local; // survives restarts: refresh token, outbox, settings
const session = chrome.storage.session; // memory only, cleared when Chrome closes: access token
const SAVE_PATH = "/api/v1/extension/applications";
const ALARM = "drain-outbox";

async function settings() {
  const s = await local.get(["apiBase", "appUrl"]);
  return { apiBase: (s.apiBase || DEFAULTS.apiBase).replace(/\/+$/, ""), appUrl: s.appUrl || DEFAULTS.appUrl };
}

// ---------- HTTP ----------

async function rawFetch(path, init = {}) {
  const { apiBase } = await settings();
  const headers = { "Content-Type": "application/json", "X-Request-ID": crypto.randomUUID(), ...init.headers };
  return fetch(apiBase + path, { ...init, headers });
}

async function storeTokens(data) {
  await local.set({ refreshToken: data.refresh_token, user: data.user });
  await session.set({ accessToken: data.access_token });
}

async function clearTokens() {
  await local.remove(["refreshToken", "user"]);
  await session.remove("accessToken");
}

// One refresh at a time: if 3 requests get a 401 together, they share one refresh call.
// (Two parallel refreshes would send the same refresh token twice, which the server
// treats as theft and answers by ending the whole login.)
let refreshing = null;
function refreshAccess() {
  refreshing ??= (async () => {
    const { refreshToken } = await local.get("refreshToken");
    if (!refreshToken) return false;
    try {
      const res = await rawFetch("/api/v1/extension/auth/refresh", {
        method: "POST",
        body: JSON.stringify({ refresh_token: refreshToken }),
      });
      if (res.ok) {
        await storeTokens(await res.json());
        return true;
      }
      if (res.status === 401) await clearTokens(); // the login ended: sign in again
      return false;
    } catch {
      return false; // offline: keep the tokens and try later
    }
  })().finally(() => (refreshing = null));
  return refreshing;
}

// Authenticated call. On a 401 it refreshes once and replays the request once.
async function api(path, init = {}) {
  const send = async () => {
    const { accessToken } = await session.get("accessToken");
    const auth = accessToken ? { Authorization: `Bearer ${accessToken}` } : {};
    return rawFetch(path, { ...init, headers: { ...init.headers, ...auth } });
  };
  const res = await send();
  if (res.status !== 401) return res;
  return (await refreshAccess()) ? send() : res;
}

// ---------- Outbox ----------

async function loadOutbox() {
  return (await local.get("outbox")).outbox || OB.empty();
}

async function refreshBadge(state) {
  const n = state.items.length;
  await chrome.action.setBadgeText({ text: n ? String(n) : "" });
  await chrome.action.setBadgeBackgroundColor({ color: "#4f46e5" });
}

async function scheduleWake(state) {
  const at = OB.nextWake(state);
  if (at === null) return chrome.alarms.clear(ALARM);
  // Chrome runs alarms at most every 30 s, which matches the first backoff step.
  return chrome.alarms.create(ALARM, { when: Math.max(at, Date.now() + 30_000) });
}

async function rememberSaved(item, status, body) {
  const { saved = {}, today = {} } = await local.get(["saved", "today"]);
  saved[item.job.job_url] = { id: body?.id, status: body?.status, existed: status === 200 };
  const date = new Date().toLocaleDateString("en-CA"); // YYYY-MM-DD in local time
  const count = today.date === date ? today.count : 0;
  await local.set({ saved, today: { date, count: status === 201 ? count + 1 : count } });
}

const sync = self.JH.makeSync({
  load: loadOutbox,
  async store(state) {
    await local.set({ outbox: state });
    await refreshBadge(state);
    await scheduleWake(state);
  },
  async post(item) {
    if (!(await local.get("refreshToken")).refreshToken) return { status: 401 }; // signed out
    const res = await api(SAVE_PATH, {
      method: "POST",
      headers: { "Idempotency-Key": item.id }, // the same key on every retry of this save
      body: JSON.stringify({ ...item.job, status: item.status }),
    });
    return { status: res.status, retryAfter: res.headers.get("Retry-After"), body: await res.json().catch(() => null) };
  },
  onSaved: rememberSaved,
  now: () => Date.now(),
  rand: Math.random,
  makeId: () => crypto.randomUUID(),
});
const drain = () => sync.drain();
const mutateOutbox = (fn) => sync.mutate(fn);

async function save(job, status) {
  const queued = await sync.save(job, status);
  const still = (await loadOutbox()).items.some((i) => i.id === queued.id);
  if (still) return { result: "queued" };
  const { saved = {} } = await local.get("saved");
  const entry = saved[job.job_url];
  if (!entry) return { result: "failed" }; // went to the failed list (e.g. a 422)
  return { result: entry.existed ? "existing" : "saved", entry };
}

// ---------- Daily checklist reminder (Step 7) ----------

const REMINDER = "habit-reminder";

async function scheduleReminder() {
  const { reminderEnabled = true, reminderTime = self.JH.reminder.DEFAULT_TIME } = await local.get([
    "reminderEnabled",
    "reminderTime",
  ]);
  await chrome.alarms.clear(REMINDER);
  // One alarm at a time, re-made after each firing, so the local time stays right across
  // daylight-saving changes (a 24 h period would drift by an hour).
  if (reminderEnabled) {
    await chrome.alarms.create(REMINDER, { when: self.JH.reminder.nextReminderAt(new Date(), reminderTime) });
  }
}

async function showReminder() {
  let message = "Time to tick off today's tasks.";
  try {
    const res = await api("/api/v1/checklist/week");
    if (res.ok) message = self.JH.reminder.reminderText(await res.json()) || message;
  } catch {
    // offline: the generic message is fine
  }
  await chrome.notifications.create(REMINDER, {
    type: "basic",
    iconUrl: "icons/icon-128.png",
    title: "Daily checklist",
    message,
  });
}

chrome.notifications.onClicked.addListener(async (id) => {
  if (id !== REMINDER) return;
  const { appUrl } = await settings();
  await chrome.tabs.create({ url: `${appUrl}/habits` });
  chrome.notifications.clear(id);
});

chrome.runtime.onInstalled.addListener(() => scheduleReminder());

// ---------- Events ----------

chrome.alarms.onAlarm.addListener(async (alarm) => {
  if (alarm.name === ALARM) drain();
  if (alarm.name === REMINDER) {
    await showReminder();
    await scheduleReminder(); // tomorrow at the same local time
  }
});

chrome.runtime.onStartup.addListener(() => {
  drain();
  scheduleReminder();
});

chrome.commands.onCommand.addListener(async (command) => {
  if (command !== "save-job") return;
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  try {
    const { job } = await chrome.tabs.sendMessage(tab.id, { type: "readJob" });
    if (job) await save(job, "saved");
  } catch {
    // not a LinkedIn/Naukri page: nothing to save
  }
});

const handlers = {
  async state() {
    const [{ refreshToken, user, today = {}, reminderEnabled = true, reminderTime }, outbox, s] = await Promise.all([
      local.get(["refreshToken", "user", "today", "reminderEnabled", "reminderTime"]),
      loadOutbox(),
      settings(),
    ]);
    const date = new Date().toLocaleDateString("en-CA");
    return {
      signedIn: Boolean(refreshToken),
      user,
      queued: outbox.items.length,
      dead: outbox.dead.length,
      savedToday: today.date === date ? today.count : 0,
      reminderEnabled,
      reminderTime: reminderTime || self.JH.reminder.DEFAULT_TIME,
      ...s,
    };
  },
  async login({ email, password }) {
    try {
      const res = await rawFetch("/api/v1/extension/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      const data = await res.json().catch(() => null);
      if (!res.ok) return { ok: false, message: data?.error?.message || `Error ${res.status}` };
      await storeTokens(data);
      drain(); // anything saved while signed out goes now
      return { ok: true };
    } catch {
      return { ok: false, message: "Can't reach the API. Is it running?" };
    }
  },
  async logout() {
    const { refreshToken } = await local.get("refreshToken");
    rawFetch("/api/v1/extension/auth/logout", {
      method: "POST",
      body: JSON.stringify({ refresh_token: refreshToken || "-" }),
    }).catch(() => {});
    await clearTokens();
    return { ok: true };
  },
  async save({ job, status }) {
    return save(job, status);
  },
  async lookup({ job_url }) {
    const { saved = {} } = await local.get("saved");
    return saved[job_url] || null;
  },
  async retryDead() {
    await mutateOutbox((s) => ({
      items: [...s.items, ...s.dead.map((d) => ({ ...d, attempts: 0, nextAt: Date.now() }))],
      dead: [],
    }));
    await drain();
    return { ok: true };
  },
  async setSettings({ apiBase, appUrl, reminderEnabled, reminderTime }) {
    await local.set({ apiBase, appUrl, reminderEnabled, reminderTime });
    await scheduleReminder();
    return { ok: true };
  },
};

chrome.runtime.onMessage.addListener((msg, _sender, reply) => {
  const handler = handlers[msg.type];
  if (!handler) return false;
  handler(msg).then(reply, (err) => reply({ ok: false, message: String(err) }));
  return true; // we answer asynchronously
});
