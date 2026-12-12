// /applications: the list, with status filter pills, search and paging.
// Filters live in the URL (?status=&q=&page=) so a refresh or a shared link keeps them.
import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api, formatDate, STATUSES, type Application, type Page } from "../api";
import { AddApplicationSheet } from "../components/AddApplicationSheet";
import { StatusPill } from "../components/StatusPill";
import { STATUS_LABEL } from "../labels";

const PAGE_SIZE = 20;

export function ApplicationsPage() {
  const [params, setParams] = useSearchParams();
  const status = params.get("status") ?? "";
  const q = params.get("q") ?? "";
  const page = Number(params.get("page") ?? 1);

  const [data, setData] = useState<Page<Application> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState(q);
  const [adding, setAdding] = useState(false);
  const navigate = useNavigate();

  // Change one URL param; any filter change sends you back to page 1.
  const update = useCallback(
    (key: string, value: string) =>
      setParams((p) => {
        if (value) p.set(key, value);
        else p.delete(key);
        if (key !== "page") p.delete("page");
        return p;
      }),
    [setParams],
  );

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setData(await api.list({ status, q, page, size: PAGE_SIZE }));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }, [status, q, page]);

  useEffect(() => {
    load();
  }, [load]);

  // Debounce: wait 300 ms after the last keystroke before searching.
  useEffect(() => {
    const t = setTimeout(() => search !== q && update("q", search.trim()), 300);
    return () => clearTimeout(t);
  }, [search, q, update]);

  const pages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1;
  const filtered = Boolean(status || q);

  return (
    <main className="mx-auto max-w-3xl px-4 py-10">
      <header className="mb-6 flex items-center justify-between">
        <h1 className="font-display text-4xl">Applications</h1>
        <button onClick={() => setAdding(true)}
          className="rounded-sm bg-accent px-4 py-2 text-sm font-medium text-accent-ink hover:bg-accent-hover">
          + Add
        </button>
      </header>

      <nav aria-label="Filter by status" className="mb-4 flex flex-wrap gap-2">
        {["", ...STATUSES].map((s) => (
          <button key={s || "all"} onClick={() => update("status", s)} aria-pressed={status === s}
            className={`rounded-full border px-3 py-1 text-sm ${
              status === s
                ? "border-accent bg-accent-tint text-accent"
                : "border-border bg-surface text-ink-muted hover:border-border-strong"
            }`}>
            {s ? STATUS_LABEL[s as keyof typeof STATUS_LABEL] : "All"}
          </button>
        ))}
      </nav>

      <input type="search" value={search} onChange={(e) => setSearch(e.target.value)}
        placeholder="Search company or role" aria-label="Search"
        className="mb-4 w-full rounded-sm border border-border-strong bg-surface px-3 py-2 text-sm placeholder:text-ink-muted" />

      {error ? (
        <div role="alert" className="flex items-center justify-between rounded-md border px-4 py-3 text-sm"
          style={{ background: "var(--status-rejected-tint)", borderColor: "var(--status-rejected-dot)" }}>
          <span>{error}</span>
          <button onClick={load} className="font-medium text-accent hover:underline">Retry</button>
        </div>
      ) : loading && !data ? (
        <SkeletonRows />
      ) : data && data.items.length === 0 ? (
        <EmptyState filtered={filtered} onAdd={() => setAdding(true)}
          onClear={() => { setSearch(""); setParams({}); }} />
      ) : (
        <ul className={`divide-y divide-border rounded-md border border-border bg-surface ${loading ? "opacity-60" : ""}`}>
          {data?.items.map((a) => (
            <li key={a.id}>
              <Link to={`/applications/${a.id}`} className="block px-4 py-3 hover:bg-surface-2">
                <div className="flex items-center justify-between gap-3">
                  <span className="truncate font-medium">{a.company}</span>
                  <StatusPill status={a.status} />
                </div>
                <div className="mt-0.5 flex justify-between gap-3 text-sm text-ink-muted">
                  <span className="truncate">{a.role} · {a.platform}</span>
                  <span className="shrink-0 font-mono text-xs">
                    {a.applied_at ? `Applied ${formatDate(a.applied_at)}` : `Added ${formatDate(a.created_at)}`}
                  </span>
                </div>
              </Link>
            </li>
          ))}
        </ul>
      )}

      {data && data.total > PAGE_SIZE && (
        <div className="mt-4 flex items-center justify-between text-sm">
          <button disabled={page <= 1} onClick={() => update("page", String(page - 1))}
            className="rounded-sm px-3 py-1 hover:bg-surface-2 disabled:opacity-40">← Prev</button>
          <span className="font-mono text-ink-muted">{page} / {pages}</span>
          <button disabled={page >= pages} onClick={() => update("page", String(page + 1))}
            className="rounded-sm px-3 py-1 hover:bg-surface-2 disabled:opacity-40">Next →</button>
        </div>
      )}

      {adding && (
        <AddApplicationSheet onClose={() => setAdding(false)}
          onCreated={(a) => navigate(`/applications/${a.id}`)} />
      )}
    </main>
  );
}

function SkeletonRows() {
  return (
    <ul aria-busy="true" aria-label="Loading" className="divide-y divide-border rounded-md border border-border bg-surface">
      {Array.from({ length: 5 }, (_, i) => (
        <li key={i} className="animate-pulse px-4 py-3">
          <div className="h-4 w-1/3 rounded-sm bg-surface-2" />
          <div className="mt-2 h-3 w-1/2 rounded-sm bg-surface-2" />
        </li>
      ))}
    </ul>
  );
}

function EmptyState(props: { filtered: boolean; onAdd: () => void; onClear: () => void }) {
  return (
    <div className="rounded-md border border-dashed border-border-strong px-6 py-12 text-center">
      {props.filtered ? (
        <>
          <p className="font-display text-xl">Nothing matches</p>
          <p className="mt-1 text-sm text-ink-muted">Try another status or search term.</p>
          <button onClick={props.onClear} className="mt-4 text-sm font-medium text-accent hover:underline">
            Clear filters
          </button>
        </>
      ) : (
        <>
          <p className="font-display text-xl">No applications yet</p>
          <p className="mt-1 text-sm text-ink-muted">
            Save jobs you want to apply to here, instead of losing the links in chats.
          </p>
          <button onClick={props.onAdd}
            className="mt-4 rounded-sm bg-accent px-4 py-2 text-sm font-medium text-accent-ink hover:bg-accent-hover">
            Add your first job
          </button>
        </>
      )}
    </div>
  );
}
