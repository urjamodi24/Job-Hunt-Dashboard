// Small fetch wrapper: one place for the base URL, JSON headers and error handling.
// Every page calls these functions instead of fetch() directly.

const BASE = (import.meta.env.VITE_API_URL ?? "http://localhost:8000") + "/api/v1";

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

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(BASE + path, {
      ...init,
      headers: { "Content-Type": "application/json", ...init.headers },
    });
  } catch {
    throw new ApiError(0, "network", "Can't reach the API. Is the backend running?");
  }
  if (res.status === 204) return undefined as T;
  const body = await res.json().catch(() => null);
  if (!res.ok) {
    const err = body?.error ?? {};
    throw new ApiError(res.status, err.code ?? "unknown", err.message ?? res.statusText);
  }
  return body as T;
}

const json = (method: string, data: unknown): RequestInit => ({
  method,
  body: JSON.stringify(data),
});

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
};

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
