// "Today's habits" on the dashboard: today's column of the checklist, tickable in place.
import { Link } from "react-router-dom";
import { useChecklist } from "../../hooks/useChecklist";
import { Card } from "./Card";

export function HabitsStrip() {
  const { week, error, loading, load, toggle } = useChecklist();
  const todayIdx = week ? week.days.indexOf(week.today) : -1;
  const done = week ? week.habits.filter((h) => h.days[todayIdx]).length : 0;
  const title = week?.habits.length ? `Today's habits · ${done} of ${week.habits.length}` : "Today's habits";

  return (
    <Card title={title} loading={loading && !week} error={error} onRetry={load}>
      {week && week.habits.length === 0 ? (
        <p className="text-sm text-ink-muted">
          No daily tasks yet.{" "}
          <Link to="/habits" className="font-medium text-accent hover:underline">Set up your checklist</Link>
        </p>
      ) : (
        <div className="flex flex-wrap gap-2">
          {week?.habits.map((h) => (
            <label key={h.id}
              className={`flex cursor-pointer items-center gap-2 rounded-full border px-3 py-1.5 text-sm ${h.days[todayIdx] ? "border-accent bg-accent-tint text-accent" : "border-border"}`}>
              <input type="checkbox" checked={h.days[todayIdx]} onChange={() => toggle(h.id, todayIdx)}
                className="h-4 w-4 accent-[var(--accent)]" />
              {h.name}
            </label>
          ))}
          <Link to="/habits" className="self-center text-sm text-accent hover:underline">Week view →</Link>
        </div>
      )}
    </Card>
  );
}
