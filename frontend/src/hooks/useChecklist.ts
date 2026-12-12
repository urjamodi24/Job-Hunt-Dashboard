// Loads one week of the checklist and ticks boxes optimistically: the box flips at once,
// and flips back (with a message) if the server says no. Used by /habits and the dashboard.
import { useCallback, useEffect, useState } from "react";
import { habitsApi, type Week } from "../api";

export function useChecklist(start?: string) {
  const [week, setWeek] = useState<Week | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setWeek(await habitsApi.week(start));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }, [start]);

  useEffect(() => {
    load();
  }, [load]);

  const flip = (w: Week, habitId: number, dayIndex: number): Week => ({
    ...w,
    habits: w.habits.map((h) => {
      if (h.id !== habitId) return h;
      const days = h.days.map((d, i) => (i === dayIndex ? !d : d));
      return { ...h, days, done_count: days.filter(Boolean).length };
    }),
  });

  async function toggle(habitId: number, dayIndex: number) {
    if (!week) return;
    const row = week.habits.find((h) => h.id === habitId);
    if (!row) return;
    const done = !row.days[dayIndex];
    setError(null);
    setWeek((w) => (w ? flip(w, habitId, dayIndex) : w)); // optimistic
    try {
      await habitsApi.setLog(habitId, week.days[dayIndex], done);
      // Streaks are computed on the server; refresh them quietly.
      const fresh = await habitsApi.week(week.start);
      setWeek(fresh);
    } catch (err) {
      setWeek((w) => (w ? flip(w, habitId, dayIndex) : w)); // roll back
      setError(`Couldn't save that tick: ${(err as Error).message}`);
    }
  }

  return { week, error, loading, load, toggle };
}
