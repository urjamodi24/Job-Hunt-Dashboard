// Jobs waiting 7+ days with no news. "Follow up" snoozes one for another 7 days.
import { useState } from "react";
import { Link } from "react-router-dom";
import { api, type Dashboard } from "../../api";

export function FollowUpList(props: { data: Dashboard["follow_ups"]; onChange: () => void }) {
  const [busy, setBusy] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function followUp(id: number) {
    setBusy(id);
    setError(null);
    try {
      await api.followUp(id);
      props.onChange(); // reload the dashboard so the row disappears
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(null);
    }
  }

  if (props.data.total === 0) {
    return <p className="text-sm text-ink-muted">Nothing to chase. Nice.</p>;
  }
  return (
    <>
      <ul className="divide-y divide-border-strong">
        {props.data.items.map((f) => (
          <li key={f.id} className="flex items-center justify-between gap-3 py-2">
            <Link to={`/applications/${f.id}`} className="min-w-0 hover:underline">
              <span className="block truncate font-medium">{f.company}</span>
              <span className="block truncate text-xs text-ink-muted">
                {f.role} · <span className="font-mono">{f.days_waiting}</span> days waiting
              </span>
            </Link>
            <button
              onClick={() => followUp(f.id)}
              disabled={busy === f.id}
              className="shrink-0 rounded-sm border border-border-strong bg-surface px-3 py-1 text-xs font-medium hover:bg-surface-2 disabled:opacity-60"
            >
              {busy === f.id ? "…" : "Follow up"}
            </button>
          </li>
        ))}
      </ul>
      {props.data.total > props.data.items.length && (
        <p className="mt-2 text-xs text-ink-muted">
          +{props.data.total - props.data.items.length} more waiting
        </p>
      )}
      {error && (
        <p role="alert" className="mt-2 text-xs" style={{ color: "var(--status-rejected-ink)" }}>
          {error}
        </p>
      )}
    </>
  );
}
