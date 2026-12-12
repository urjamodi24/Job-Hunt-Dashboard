// Small fetch wrapper: one place for the base URL, JSON headers and error handling.
// Every page calls these functions instead of fetch() directly.

// Dev: the API on localhost:8000. Production: "" means same-origin /api/v1, which Vercel
// forwards to Render (vercel.json). The browser then only talks to one domain, so the
// refresh cookie is first-party and isn't blocked as a third-party cookie.
const BASE =
  (import.meta.env.VITE_API_URL ?? (import.meta.env.DEV ? "http://localhost:8000" : "")) +
  "/api/v1";

export const STATUSES = [
  "saved",
  "applied",
  "screening",
  "interview",
  "offer",
  "rejected",
  "withdrawn",
  "not_applied",
] as const;
export type Status = (typeof STATUSES)[number];
export type Platform = "linkedin" | "naukri" | "other";

export interface Application {
  id: number;
  company: string;
  role: string;
  platform: Platform;
  job_id: string | null;
  job_url: string | null;
  status: Status;
  not_applied_reason: string | null;
  applied_at: string | null;
  follow_up_on: string | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
}

export interface Round {
  id: number;
  round_no: number;
  kind: string;
  scheduled_at: string | null;
  outcome: string | null;
}

export interface StatusChange {
  from_status: Status | null;
  to_status: Status;
  changed_at: string;
}

export interface ApplicationDetail extends Application {
  rounds: Round[];
  history: StatusChange[];
}

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  size: number;
}

export type NewApplication = Pick<Application, "company" | "role" | "platform"> &
  Partial<Pick<Application, "job_id" | "job_url" | "not_applied_reason" | "notes">> & {
    status: "saved" | "applied";
  };

// The backend always sends {"error": {"code", "message"}}; we turn that into a JS Error.
export class ApiError extends Error {
  status: number;
  code: string;
  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

// ---------- Auth state ----------
// The access token lives only in this variable (memory), never in localStorage, so a
// malicious script can't read it from storage. A page reload loses it; the app then asks
// /auth/refresh for a new one using the httpOnly cookie, which JavaScript can't see at all.
let accessToken: string | null = null;
let onAuthLost: () => void = () => {};

export function setAccessToken(token: string | null) {
  accessToken = token;
}
// AuthProvider registers this, so a failed refresh anywhere sends the user to /login.
export function setOnAuthLost(fn: () => void) {
  onAuthLost = fn;
}

export interface User {
  id: number;
  email: string;
  timezone: string; // IANA name; decides when "today" starts for the checklist
  created_at: string;
}
export interface TokenOut {
  access_token: string;
  expires_in: number;
  user: User;
}

async function send(path: string, init: RequestInit): Promise<Response> {
  try {
    return await fetch(BASE + path, {
      ...init,
      credentials: "include", // send/receive the refresh cookie
      headers: {
        "Content-Type": "application/json",
        // A fresh id per request. The API logs it and sends it back, so an error the user
        // reports can be matched to one log line.
        "X-Request-ID": crypto.randomUUID(),
        ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
        ...init.headers,
      },
    });
  } catch {
    throw new ApiError(0, "network", "Can't reach the API. Is the backend running?");
  }
}

async function parse<T>(res: Response): Promise<T> {
  if (res.status === 204) return undefined as T;
  const body = await res.json().catch(() => null);
  if (!res.ok) {
    const err = body?.error ?? {};
    if (res.status === 429) {
      // Rate limited: say when to try again instead of showing a raw error.
      const wait = Number(res.headers.get("Retry-After")) || 60;
      throw new ApiError(429, "rate_limited", `Too many requests. Please try again in ${wait} s.`);
    }
    throw new ApiError(res.status, err.code ?? "unknown", err.message ?? res.statusText);
  }
  return body as T;
}

// One refresh at a time. Refresh tokens work only once, so if three requests hit 401
// together and each called /refresh, the 2nd and 3rd would look like token theft and the
// server would end the session. Sharing one promise makes them all wait for the same call.
let refreshing: Promise<TokenOut | null> | null = null;

export function refreshSession(): Promise<TokenOut | null> {
  refreshing ??= (async () => {
    try {
      const out = await parse<TokenOut>(await send("/auth/refresh", { method: "POST" }));
      setAccessToken(out.access_token);
      return out;
    } catch {
      setAccessToken(null);
      return null;
    } finally {
      refreshing = null;
    }
  })();
  return refreshing;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let res = await send(path, init);
  // Access token expired (or missing after a reload)? Refresh once and replay the request.
  if (res.status === 401 && !path.startsWith("/auth/")) {
    if (await refreshSession()) {
      res = await send(path, init);
    } else {
      onAuthLost();
    }
  }
  return parse<T>(res);
}

const json = (method: string, data: unknown): RequestInit => ({
  method,
  body: JSON.stringify(data),
});

export const authApi = {
  register: async (email: string, password: string) => {
    const out = await request<TokenOut>("/auth/register", json("POST", { email, password }));
    setAccessToken(out.access_token);
    return out.user;
  },
  login: async (email: string, password: string) => {
    const out = await request<TokenOut>("/auth/login", json("POST", { email, password }));
    setAccessToken(out.access_token);
    return out.user;
  },
  logout: async () => {
    try {
      await request<void>("/auth/logout", { method: "POST" });
    } finally {
      setAccessToken(null); // forget the token even if the network call failed
    }
  },
};

export const api = {
  list: (params: { status?: string; q?: string; page?: number; size?: number }) => {
    const qs = new URLSearchParams();
    for (const [k, v] of Object.entries(params)) if (v) qs.set(k, String(v));
    return request<Page<Application>>(`/applications?${qs}`);
  },
  get: (id: number) => request<ApplicationDetail>(`/applications/${id}`),
  create: (data: NewApplication) => request<Application>("/applications", json("POST", data)),
  remove: (id: number) => request<void>(`/applications/${id}`, { method: "DELETE" }),
  transitions: () => request<Record<string, Status[]>>("/applications/transitions"),
  move: (id: number, to_status: Status, reason?: string) =>
    request<Application>(`/applications/${id}/transitions`, json("POST", { to_status, reason })),
  addRound: (id: number, data: { kind: string; scheduled_at?: string | null }) =>
    request<Round>(`/applications/${id}/rounds`, json("POST", data)),
  // "Follow up" button: remind me again in 7 days.
  followUp: (id: number) =>
    request<Application>(`/applications/${id}/follow-up`, { method: "POST" }),
  dashboard: (range: DashboardRange) => request<Dashboard>(`/dashboard?range=${range}`),
};

// ---------- Daily checklist (Step 7) ----------
export interface Habit {
  id: number;
  name: string;
  time_estimate: number | null; // minutes
  sort_order: number;
  active: boolean;
}
export interface WeekRow extends Habit {
  days: boolean[]; // Monday to Sunday
  done_count: number;
  current_streak: number;
  best_streak: number;
}
export interface Week {
  start: string; // Monday, YYYY-MM-DD
  days: string[];
  today: string; // in the user's time zone
  timezone: string;
  habits: WeekRow[];
}

export const habitsApi = {
  week: (start?: string) => request<Week>(`/checklist/week${start ? `?start=${start}` : ""}`),
  create: (name: string, time_estimate: number | null) =>
    request<Habit>("/habits", json("POST", { name, time_estimate })),
  presets: () => request<Habit[]>("/habits/presets", { method: "POST" }),
  update: (id: number, data: Partial<Pick<Habit, "name" | "time_estimate" | "active">>) =>
    request<Habit>(`/habits/${id}`, json("PATCH", data)),
  // PUT is idempotent: a double click or a retry leaves the same state.
  setLog: (id: number, day: string, done: boolean) =>
    request<{ done: boolean }>(`/habits/${id}/logs/${day}`, json("PUT", { done })),
  setTimezone: (timezone: string) => request<User>("/auth/me", json("PATCH", { timezone })),
};

// "2026-12-07" + n days, without time-zone surprises (dates only, computed in UTC).
export function addDays(day: string, n: number): string {
  const d = new Date(`${day}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}

export const RANGES = ["7d", "30d", "90d"] as const;
export type DashboardRange = (typeof RANGES)[number];

export interface Dashboard {
  range: DashboardRange;
  start: string;
  today: string;
  total: number;
  kpis: { applied: number; interviews: number; offers: number; response_rate: number | null };
  by_status: { status: Status; count: number }[];
  by_platform: { platform: Platform; count: number }[]; // not shown in the UI yet
  series: { bucket: "day" | "week"; points: { start: string; count: number }[] };
  follow_ups: {
    total: number;
    items: { id: number; company: string; role: string; status: Status; days_waiting: number }[];
  };
  summary: string;
}

// The API stores UTC without a "Z"; add it so the browser converts to local time.
export function formatDate(iso: string | null, withTime = false): string {
  if (!iso) return "—";
  const d = new Date(iso.length === 10 ? iso : iso + "Z");
  return d.toLocaleString(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
    ...(withTime ? { hour: "2-digit", minute: "2-digit" } : {}),
  });
}
