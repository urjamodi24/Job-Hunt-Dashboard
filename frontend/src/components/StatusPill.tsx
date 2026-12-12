import type { Status } from "../api";
import { STATUS_LABEL } from "../labels";

// not_applied and withdrawn share the grey "closed" colours.
const tone = (s: Status) => (s === "not_applied" || s === "withdrawn" ? "closed" : s);

export function StatusPill({ status }: { status: Status }) {
  const t = tone(status);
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
