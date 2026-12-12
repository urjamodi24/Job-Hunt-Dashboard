import type { Status } from "../api";
import { STATUS_LABEL, statusTone } from "../labels";

export function StatusPill({ status }: { status: Status }) {
  const t = statusTone(status);
  return (
    <span
      className="inline-flex shrink-0 items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium"
      style={{ background: `var(--status-${t}-tint)`, color: `var(--status-${t}-ink)` }}
    >
      <span
        aria-hidden
        className="size-1.5 rounded-full"
        style={{ background: `var(--status-${t}-dot)` }}
      />
      {STATUS_LABEL[status]}
    </span>
  );
}
