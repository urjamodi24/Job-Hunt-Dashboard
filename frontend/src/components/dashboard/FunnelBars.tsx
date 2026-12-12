// Where every job stands, as plain HTML bars (no chart library needed).
// Clicking a bar opens the Applications list filtered to that status.
import { useNavigate } from "react-router-dom";
import type { Dashboard } from "../../api";
import { STATUS_LABEL, statusTone } from "../../labels";

export function FunnelBars({ rows }: { rows: Dashboard["by_status"] }) {
  const navigate = useNavigate();
  const max = Math.max(1, ...rows.map((r) => r.count));

  return (
    <ul className="space-y-1.5">
      {rows.map(({ status, count }) => (
        <li key={status}>
          <button
            onClick={() => navigate(`/applications?status=${status}`)}
            className="grid w-full grid-cols-[6.5rem_1fr_2.5rem] items-center gap-3 rounded-sm px-1 py-0.5 text-left text-sm hover:bg-surface-2"
            aria-label={`${STATUS_LABEL[status]}: ${count}. Show these applications`}
          >
            <span className="text-ink-muted">{STATUS_LABEL[status]}</span>
            <span className="h-2.5 overflow-hidden rounded-full bg-surface-2">
              <span
                className="block h-full rounded-full"
                style={{
                  width: `${(count / max) * 100}%`,
                  background: `var(--status-${statusTone(status)}-dot)`,
                }}
              />
            </span>
            <span className="text-right font-mono">{count}</span>
          </button>
        </li>
      ))}
    </ul>
  );
}
