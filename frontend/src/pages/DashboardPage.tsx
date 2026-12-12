// /dashboard ("Today"): greeting, KPIs, applications over time, funnel and follow-ups.
// One API call fills every card, so they load, fail and retry together.
import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api, RANGES, type Dashboard, type DashboardRange } from "../api";
import { useAuth } from "../auth-context";
import { AddApplicationSheet } from "../components/AddApplicationSheet";
import { AppliedChart } from "../components/dashboard/AppliedChart";
import { Card } from "../components/dashboard/Card";
import { FollowUpList } from "../components/dashboard/FollowUpList";
import { FunnelBars } from "../components/dashboard/FunnelBars";
import { HabitsStrip } from "../components/dashboard/HabitsStrip";

function greeting(): string {
  const h = new Date().getHours();
  return h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening";
}

export function DashboardPage() {
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const range = (RANGES as readonly string[]).includes(params.get("range") ?? "")
    ? (params.get("range") as DashboardRange)
    : "30d";

  const [data, setData] = useState<Dashboard | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setData(await api.dashboard(range));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }, [range]);

  useEffect(() => {
    load();
  }, [load]);

  const name = user?.email.split("@")[0] ?? "";
  const empty = data?.total === 0;
  const k = data?.kpis;
  // "—" means "no data yet", which is different from a real zero.
  const show = (n: number | undefined) => (empty || n === undefined ? "—" : String(n));
  const rate =
    !empty && k?.response_rate != null ? `${Math.round(k.response_rate * 100)}%` : "—";
  const cardState = { loading: loading && !data, error, onRetry: load };

  return (
    <main className="mx-auto max-w-5xl space-y-6 px-4 py-8">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-display text-4xl">
            {greeting()}, {name}
          </h1>
          <p className="mt-1 text-ink-muted">{data?.summary ?? " "}</p>
        </div>
        <div className="flex items-center gap-3">
          <div role="group" aria-label="Date range" className="flex rounded-sm border border-border bg-surface p-0.5">
            {RANGES.map((r) => (
              <button key={r} aria-pressed={r === range}
                onClick={() => setParams({ range: r })}
                className={`rounded-sm px-3 py-1 font-mono text-xs ${r === range ? "bg-accent-tint text-accent" : "text-ink-muted hover:text-ink"}`}>
                {r}
              </button>
            ))}
          </div>
          <button onClick={() => setAdding(true)}
            className="rounded-sm bg-accent px-4 py-2 text-sm font-medium text-accent-ink hover:bg-accent-hover">
            + Log application
          </button>
        </div>
      </header>

      {empty && (
        <section className="rounded-md border border-dashed border-border-strong px-6 py-10 text-center">
          <p className="font-display text-2xl">Your dashboard fills up as you go</p>
          <p className="mx-auto mt-2 max-w-md text-sm text-ink-muted">
            Log a job you applied to, or save one you plan to apply to. Counts, the chart
            and follow-up reminders appear here automatically.
          </p>
          <button onClick={() => setAdding(true)}
            className="mt-4 rounded-sm bg-accent px-4 py-2 text-sm font-medium text-accent-ink hover:bg-accent-hover">
            Log your first application
          </button>
        </section>
      )}

      <HabitsStrip />

      <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
        {[
          ["Applied", show(k?.applied)],
          ["Interviews", show(k?.interviews)],
          ["Offers", show(k?.offers)],
          ["Response rate", rate],
        ].map(([label, value]) => (
          <Card key={label} title={`${label} · ${range}`} {...cardState}>
            <p className="font-mono text-3xl">{value}</p>
          </Card>
        ))}
      </div>

      {!empty && (
        <div className="grid gap-4 md:grid-cols-[3fr_2fr]">
          <Card title="Applications over time" {...cardState}>
            {data && <AppliedChart series={data.series} />}
          </Card>
          <Card title={`Follow-ups due${data ? ` · ${data.follow_ups.total}` : ""}`} {...cardState}
            style={{ background: "var(--status-interview-tint)" }}>
            {data && <FollowUpList data={data.follow_ups} onChange={load} />}
          </Card>
          <Card title="Where every job stands" className="md:col-span-2" {...cardState}>
            {data && <FunnelBars rows={data.by_status} />}
          </Card>
        </div>
      )}

      {adding && (
        <AddApplicationSheet
          onClose={() => setAdding(false)}
          onCreated={() => {
            setAdding(false);
            load();
          }}
        />
      )}
    </main>
  );
}
