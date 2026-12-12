// /applications/:id: facts, "Move to" buttons, history and interview rounds.
import { useCallback, useEffect, useState, type FormEvent, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, formatDate, type ApplicationDetail, type Status } from "../api";
import { StatusPill } from "../components/StatusPill";
import { STATUS_LABEL } from "../labels";

const btn = "rounded-sm border border-border-strong bg-surface px-3 py-1.5 text-sm hover:bg-surface-2";
const input = "rounded-sm border border-border-strong bg-surface px-3 py-1.5 text-sm";

export function ApplicationDetailPage() {
  const id = Number(useParams().id);
  const navigate = useNavigate();
  const [app, setApp] = useState<ApplicationDetail | null>(null);
  const [allowed, setAllowed] = useState<Record<string, Status[]>>({});
  const [error, setError] = useState<string | null>(null);
  const [askReason, setAskReason] = useState(false);
  const [reason, setReason] = useState("");
  const [kind, setKind] = useState("");
  const [when, setWhen] = useState("");

  const load = useCallback(async () => {
    setError(null);
    try {
      // The allowed-moves map comes from the API, so UI and server never disagree.
      const [a, t] = await Promise.all([api.get(id), api.transitions()]);
      setApp(a);
      setAllowed(t);
    } catch (err) {
      setError((err as Error).message);
    }
  }, [id]);

  useEffect(() => {
    load();
  }, [load]);

  // Run an action, show its error if it fails, then reload the page data.
  async function act(fn: () => Promise<unknown>) {
    setError(null);
    try {
      await fn();
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  function move(to: Status) {
    if (to === "not_applied") return setAskReason(true); // needs a reason first
    act(() => api.move(id, to));
  }

  function addRound(e: FormEvent) {
    e.preventDefault();
    // datetime-local is local time; the API stores UTC without a zone.
    const scheduled_at = when ? new Date(when).toISOString().slice(0, 19) : null;
    act(async () => {
      await api.addRound(id, { kind, scheduled_at });
      setKind("");
      setWhen("");
    });
  }

  if (!app) {
    return (
      <main className="mx-auto max-w-3xl px-4 py-10">
        {error ? (
          <p role="alert">{error} <button onClick={load} className="text-accent hover:underline">Retry</button></p>
        ) : (
          <div className="h-24 animate-pulse rounded-md bg-surface-2" aria-busy="true" />
        )}
      </main>
    );
  }

  const next = allowed[app.status] ?? [];

  return (
    <main className="mx-auto max-w-3xl space-y-8 px-4 py-10">
      <Link to="/applications" className="text-sm text-accent hover:underline">← Applications</Link>

      <header className="flex items-start justify-between gap-4">
        <div>
          <h1 className="font-display text-4xl">{app.company}</h1>
          <p className="mt-1 text-ink-muted">{app.role}</p>
        </div>
        <StatusPill status={app.status} />
      </header>

      {error && <p role="alert" className="text-sm text-[var(--status-rejected-ink)]">{error}</p>}

      <dl className="grid grid-cols-[max-content_1fr] gap-x-6 gap-y-2 rounded-md border border-border bg-surface p-4 text-sm">
        <Fact label="Platform">{app.platform}</Fact>
        <Fact label="Job link">
          {app.job_url ? <a href={app.job_url} target="_blank" rel="noreferrer" className="break-all text-accent hover:underline">{app.job_url}</a> : "—"}
        </Fact>
        <Fact label="Applied"><span className="font-mono">{formatDate(app.applied_at)}</span></Fact>
        <Fact label="Follow up on"><span className="font-mono">{formatDate(app.follow_up_on)}</span></Fact>
        {app.not_applied_reason && <Fact label="Why not applied">{app.not_applied_reason}</Fact>}
        {app.notes && <Fact label="Notes"><span className="whitespace-pre-wrap">{app.notes}</span></Fact>}
      </dl>

      {next.length > 0 && (
        <section>
          <h2 className="mb-2 font-display text-xl">Move to</h2>
          <div className="flex flex-wrap gap-2">
            {next.map((s) => (
              <button key={s} onClick={() => move(s)} className={btn}>
                {s === "applied" ? "Mark as applied" : s === "interview" && app.status === "interview" ? "Another interview" : STATUS_LABEL[s]}
              </button>
            ))}
          </div>
          {askReason && (
            <form className="mt-3 flex gap-2"
              onSubmit={(e) => { e.preventDefault(); act(() => api.move(id, "not_applied", reason)).then(() => setAskReason(false)); }}>
              <input required autoFocus placeholder="Why aren't you applying?" value={reason}
                onChange={(e) => setReason(e.target.value)} className={`${input} flex-1`} />
              <button className="rounded-sm bg-accent px-3 py-1.5 text-sm text-accent-ink hover:bg-accent-hover">Confirm</button>
              <button type="button" onClick={() => setAskReason(false)} className={btn}>Cancel</button>
            </form>
          )}
        </section>
      )}

      <section>
        <h2 className="mb-2 font-display text-xl">Interview rounds</h2>
        {app.rounds.length === 0 && <p className="text-sm text-ink-muted">No rounds yet.</p>}
        <ol className="space-y-1 text-sm">
          {app.rounds.map((r) => (
            <li key={r.id}>
              <span className="font-mono">#{r.round_no}</span> {r.kind}
              {r.scheduled_at && <span className="ml-2 font-mono text-ink-muted">{formatDate(r.scheduled_at, true)}</span>}
            </li>
          ))}
        </ol>
        <form onSubmit={addRound} className="mt-3 flex flex-wrap gap-2">
          <input required placeholder="Round type (phone, technical…)" value={kind}
            onChange={(e) => setKind(e.target.value)} className={`${input} flex-1`} />
          <input type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)}
            className={input} aria-label="Scheduled at" />
          <button className={btn}>Add round</button>
        </form>
      </section>

      <section>
        <h2 className="mb-2 font-display text-xl">History</h2>
        <ol className="space-y-1 text-sm">
          {app.history.map((h, i) => (
            <li key={i} className="flex justify-between">
              <span>{h.from_status ? `${STATUS_LABEL[h.from_status]} → ${STATUS_LABEL[h.to_status]}` : `Created as ${STATUS_LABEL[h.to_status]}`}</span>
              <span className="font-mono text-ink-muted">{formatDate(h.changed_at, true)}</span>
            </li>
          ))}
        </ol>
      </section>

      <button
        onClick={() => confirm(`Delete ${app.company}? This can't be undone.`) &&
          act(async () => { await api.remove(id); navigate("/applications"); })}
        className="text-sm text-[var(--status-rejected-ink)] hover:underline">
        Delete application
      </button>
    </main>
  );
}

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <>
      <dt className="text-ink-muted">{label}</dt>
      <dd>{children}</dd>
    </>
  );
}
