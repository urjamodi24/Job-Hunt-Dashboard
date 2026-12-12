// The popup is a view: every action is a message to background.js, which owns the data.
const $ = (id) => document.getElementById(id);
const send = (msg) => chrome.runtime.sendMessage(msg);
const VIEWS = ["v-signed-out", "v-job", "v-saved", "v-queued", "v-no-job", "v-settings"];
let state = null;
let job = null;

function show(view) {
  for (const v of VIEWS) $(v).hidden = v !== view;
}

function showSaved(text, entry) {
  $("saved-text").textContent = text;
  $("saved-role").textContent = job.role;
  $("saved-company").textContent = job.company;
  $("saved-open").href = entry?.id ? `${state.appUrl}/applications/${entry.id}` : state.appUrl;
  show("v-saved");
}

async function readActiveJob() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  try {
    return (await chrome.tabs.sendMessage(tab.id, { type: "readJob" }))?.job || null;
  } catch {
    return null; // no content script here: not LinkedIn/Naukri
  }
}

async function render() {
  state = await send({ type: "state" });
  $("who").textContent = state.signedIn ? `Logged in as ${state.user?.email ?? ""}` : "";
  $("today").textContent = state.savedToday;
  $("open-app").href = state.appUrl;
  const parts = [];
  if (state.queued) parts.push(`${state.queued} waiting to sync`);
  if (state.dead) parts.push(`${state.dead} failed (<a href="#" id="retry">retry</a>)`);
  $("queue").innerHTML = parts.join(" · "); // only numbers and our own link, never page text
  $("queue").hidden = !parts.length;
  $("retry")?.addEventListener("click", async (e) => {
    e.preventDefault();
    await send({ type: "retryDead" });
    render();
  });

  if (!state.signedIn) return show("v-signed-out");
  job = await readActiveJob();
  if (!job) return show("v-no-job");
  const known = await send({ type: "lookup", job_url: job.job_url });
  if (known) return showSaved(`Already saved · ${known.status}`, known);
  $("job-platform").textContent = job.job_url.includes("naukri") ? "naukri" : "linkedin";
  $("job-role").textContent = job.role; // textContent, never innerHTML: page text is untrusted
  $("job-company").textContent = job.company;
  show("v-job");
}

async function saveAs(status) {
  for (const b of [$("save"), $("applied")]) b.disabled = true;
  const r = await send({ type: "save", job, status });
  for (const b of [$("save"), $("applied")]) b.disabled = false;
  if (r.result === "queued") show("v-queued");
  else if (r.result === "existing") showSaved(`Already saved · ${r.entry.status}`, r.entry);
  else if (r.result === "saved") showSaved(status === "applied" ? "Saved as applied" : "Saved", r.entry);
  else showSaved("Couldn't save this job (see the failed list)", null);
  renderFooter();
}

async function renderFooter() {
  const s = await send({ type: "state" });
  $("today").textContent = s.savedToday;
}

$("save").addEventListener("click", () => saveAs("saved"));
$("applied").addEventListener("click", () => saveAs("applied"));

$("login").addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = new FormData(e.target);
  $("login-error").textContent = "";
  const r = await send({ type: "login", email: f.get("email"), password: f.get("password") });
  if (!r.ok) $("login-error").textContent = r.message;
  else render();
});

$("gear").addEventListener("click", () => {
  const f = $("settings");
  f.apiBase.value = state.apiBase;
  f.appUrl.value = state.appUrl;
  f.reminderEnabled.checked = state.reminderEnabled;
  f.reminderTime.value = state.reminderTime;
  $("sign-out").hidden = !state.signedIn;
  show("v-settings");
});

$("settings").addEventListener("submit", async (e) => {
  e.preventDefault();
  const apiBase = e.target.apiBase.value.replace(/\/+$/, "");
  const appUrl = e.target.appUrl.value.replace(/\/+$/, "");
  // A deployed API on another host needs permission to call it (asked once).
  const origin = new URL(apiBase).origin + "/*";
  if (!(await chrome.permissions.contains({ origins: [origin] }))) {
    if (!(await chrome.permissions.request({ origins: [origin] }))) return;
  }
  const reminderEnabled = e.target.reminderEnabled.checked;
  const reminderTime = e.target.reminderTime.value || "20:00";
  await send({ type: "setSettings", apiBase, appUrl, reminderEnabled, reminderTime });
  render();
});

$("sign-out").addEventListener("click", async () => {
  await send({ type: "logout" });
  render();
});

render();
