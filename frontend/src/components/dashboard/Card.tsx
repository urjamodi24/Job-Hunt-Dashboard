// The frame every dashboard card shares: title, loading skeleton, inline error with Retry.
import type { CSSProperties, ReactNode } from "react";

export function Card(props: {
  title: string;
  loading: boolean;
  error: string | null;
  onRetry: () => void;
  children: ReactNode;
  className?: string;
  style?: CSSProperties;
}) {
  return (
    <section
      className={`rounded-md border border-border bg-surface p-4 ${props.className ?? ""}`}
      style={props.style}
      aria-busy={props.loading}
    >
      <h2 className="mb-3 text-sm font-medium text-ink-muted">{props.title}</h2>
      {props.error ? (
        <p role="alert" className="text-sm">
          <span style={{ color: "var(--status-rejected-ink)" }}>{props.error}</span>{" "}
          <button onClick={props.onRetry} className="font-medium text-accent hover:underline">
            Retry
          </button>
        </p>
      ) : props.loading ? (
        <div className="space-y-2">
          <div className="h-4 w-2/3 animate-pulse rounded-sm bg-surface-2" />
          <div className="h-4 w-1/2 animate-pulse rounded-sm bg-surface-2" />
        </div>
      ) : (
        props.children
      )}
    </section>
  );
}
