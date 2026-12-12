// /habits: the daily checklist as a Monday-to-Sunday grid, with streaks.
// Phones get a "today only" list instead of the 7-column grid.
import { useState, type FormEvent } from "react";
import { useSearchParams } from "react-router-dom";
import { addDays, habitsApi, type Week } from "../api";
import { useAuth } from "../auth-context";
import { useChecklist } from "../hooks/useChecklist";

const DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

// "Asia/Calcutta" and "Asia/Kolkata" are two names for one zone. Treat zones as the same
// if they show the same wall-clock time in January and July (covers daylight saving).
function sameZone(a: string, b: string): boolean {
  try {
    return [0, 6].every((month) => {
      const t = new Date(Date.UTC(2026, month, 15, 12));
      return t.toLocaleString("en-GB", { timeZone: a }) === t.toLocaleString("en-GB", { timeZone: b });
    });
  } catch {
    return false;
  }
}

function StreakBanner({ week }: { week: Week }) {
  const top = [...week.habits].sort((a, b) => b.current_streak - a.current_streak)[0];
  const todayIdx = week.days.indexOf(week.today);
  const doneToday = todayIdx >= 0 ? week.habits.filter((h) => h.days[todayIdx]).length : 0;
  return (
    <section className="flex flex-wrap items-center justify-between gap-2 rounded-md bg-accent-tint px-4 py-3 text-sm">
      <p>
        {top && top.current_streak > 0 ? (
          <>
            <span className="font-mono text-lg text-accent">{top.current_streak}</span>
            -day streak on <strong>{top.name}</strong>. Keep it going.
          </>
        ) : (
          "Tick a task today to start a streak."
        )}
      </p>
      {todayIdx >= 0 && (
        <p className="text-ink-muted">
          Today: <span className="font-mono">{doneToday}</span> of {week.habits.length} done
        </p>
      )}
    </section>
  );
}

export function HabitsPage() {
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const start = params.get("week") ?? undefined;
  const { week, error, loading, load, toggle } = useChecklist(start);
  const [name, setName] = useState("");
  const [minutes, setMinutes] = useState("");
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const browserTz = Intl.DateTimeFormat().resolvedOptions().timeZone;

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setFormError(null);
    try {
      await action();
      await load();
    } catch (err) {
      setFormError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function add(e: FormEvent) {
    e.preventDefault();
    if (!name.trim()) return;
    run(async () => {
      await habitsApi.create(name.trim(), minutes ? Number(minutes) : null);
      setName("");
      setMinutes("");
    });
  }

  const todayIdx = week ? week.days.indexOf(week.today) : -1;
  const isCurrentWeek = todayIdx >= 0;

  return (
    <main className="mx-auto max-w-5xl space-y-6 px-4 py-8">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-display text-4xl">Daily checklist</h1>
          <p className="mt-1 text-sm text-ink-muted">
            Days follow your time zone: {week?.timezone ?? user?.timezone}
            {week && browserTz && !sameZone(browserTz, week.timezone) && (
              <>
                {" · "}
                <button className="text-accent hover:underline"
                  onClick={() => run(() => habitsApi.setTimezone(browserTz))}>
                  use {browserTz}
                </button>
              </>
            )}
          </p>
        </div>
        {week && (
          <nav aria-label="Week" className="flex items-center gap-1 text-sm">
            <button className="rounded-sm border border-border bg-surface px-3 py-1.5"
              onClick={() => setParams({ week: addDays(week.start, -7) })}>
              ‹ Previous
            </button>
            <button className="rounded-sm border border-border bg-surface px-3 py-1.5 disabled:opacity-50"
              disabled={isCurrentWeek} onClick={() => setParams({})}>
              This week
            </button>
            <button className="rounded-sm border border-border bg-surface px-3 py-1.5 disabled:opacity-50"
              disabled={isCurrentWeek} onClick={() => setParams({ week: addDays(week.start, 7) })}>
              Next ›
            </button>
          </nav>
        )}
      </header>

      {error && (
        <p role="alert" className="text-sm" style={{ color: "var(--status-rejected-ink)" }}>
          {error}{" "}
          <button onClick={load} className="font-medium text-accent hover:underline">Retry</button>
        </p>
      )}
      {loading && !week && <p className="text-sm text-ink-muted" aria-busy="true">Loading…</p>}

      {week && week.habits.length === 0 && (
        <section className="rounded-md border border-dashed border-border-strong px-6 py-10 text-center">
          <p className="font-display text-2xl">Build the daily habits that get you hired</p>
          <p className="mx-auto mt-2 max-w-md text-sm text-ink-muted">
            Start with the six suggested tasks (DSA, this week's topic, applications,
            referrals, speaking practice, revision), or add your own below.
          </p>
          <button disabled={busy} onClick={() => run(habitsApi.presets)}
            className="mt-4 rounded-sm bg-accent px-4 py-2 text-sm font-medium text-accent-ink hover:bg-accent-hover disabled:opacity-60">
            Add the 6 suggested tasks
          </button>
        </section>
      )}

      {week && week.habits.length > 0 && (
        <>
          <StreakBanner week={week} />

          {/* Desktop and tablet: the full week. */}
          <div className="hidden overflow-x-auto rounded-md border border-border bg-surface md:block">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border text-left text-ink-muted">
                  <th className="px-4 py-2 font-medium">Task</th>
                  <th className="px-2 py-2 font-medium">Time</th>
                  <th className="px-2 py-2 font-medium">Done (of 7)</th>
                  {week.days.map((d, i) => (
                    <th key={d} scope="col"
                      className={`px-2 py-2 text-center font-medium ${i === todayIdx ? "bg-accent-tint text-accent" : ""}`}>
                      {DAY_NAMES[i]}
                      <span className="block font-mono text-xs">{d.slice(8)}</span>
                    </th>
                  ))}
                  <th className="px-2 py-2"><span className="sr-only">Actions</span></th>
                </tr>
              </thead>
              <tbody>
                {week.habits.map((h) => (
                  <tr key={h.id} className="border-b border-border last:border-0">
                    <th scope="row" className="px-4 py-2 text-left font-normal">
                      {h.name}
                      {h.current_streak > 1 && (
                        <span className="ml-2 font-mono text-xs text-accent">{h.current_streak}d streak</span>
                      )}
                    </th>
                    <td className="px-2 py-2 font-mono text-xs text-ink-muted">
                      {h.time_estimate ? `${h.time_estimate}m` : "—"}
                    </td>
                    <td className="px-2 py-2 font-mono">{h.done_count}/7</td>
                    {week.days.map((d, i) => {
                      const future = d > week.today;
                      return (
                        <td key={d} className={`px-2 py-2 text-center ${i === todayIdx ? "bg-accent-tint" : ""}`}>
                          <input type="checkbox" checked={h.days[i]} disabled={future}
                            onChange={() => toggle(h.id, i)}
                            aria-label={`${h.name}, ${DAY_NAMES[i]} ${d}`}
                            className="h-4 w-4 accent-[var(--accent)] disabled:opacity-30" />
                        </td>
                      );
                    })}
                    <td className="px-2 py-2 text-right">
                      <button className="text-xs text-ink-muted hover:text-ink"
                        onClick={() => run(() => habitsApi.update(h.id, { active: false }))}>
                        Archive
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Phones: today only (or a message when looking at another week). */}
          <section className="space-y-2 md:hidden">
            {isCurrentWeek ? (
              week.habits.map((h) => (
                <label key={h.id}
                  className="flex items-center gap-3 rounded-md border border-border bg-surface px-4 py-3">
                  <input type="checkbox" checked={h.days[todayIdx]}
                    onChange={() => toggle(h.id, todayIdx)} className="h-5 w-5 accent-[var(--accent)]" />
                  <span className="flex-1">{h.name}</span>
                  <span className="font-mono text-xs text-ink-muted">{h.done_count}/7</span>
                </label>
              ))
            ) : (
              <p className="text-sm text-ink-muted">Past weeks show on a wider screen.</p>
            )}
          </section>
        </>
      )}

      {week && (
        <form onSubmit={add} className="flex flex-wrap items-end gap-2">
          <label className="flex flex-1 flex-col gap-1 text-xs text-ink-muted">
            New task
            <input value={name} onChange={(e) => setName(e.target.value)} maxLength={100}
              placeholder="e.g. System design: 1 video"
              className="rounded-sm border border-border bg-surface px-3 py-2 text-sm text-ink" />
          </label>
          <label className="flex w-28 flex-col gap-1 text-xs text-ink-muted">
            Minutes
            <input value={minutes} onChange={(e) => setMinutes(e.target.value)} type="number" min={1} max={600}
              className="rounded-sm border border-border bg-surface px-3 py-2 text-sm text-ink" />
          </label>
          <button disabled={busy || !name.trim()}
            className="rounded-sm bg-accent px-4 py-2 text-sm font-medium text-accent-ink hover:bg-accent-hover disabled:opacity-60">
            Add task
          </button>
          {formError && <p role="alert" className="w-full text-sm" style={{ color: "var(--status-rejected-ink)" }}>{formError}</p>}
        </form>
      )}
    </main>
  );
}
