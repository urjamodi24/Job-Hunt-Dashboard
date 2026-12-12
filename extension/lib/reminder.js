// When the daily checklist reminder should fire next. Pure, so Node can test it.
(function (root) {
  const DEFAULT_TIME = "20:00"; // 8 PM, in the computer's local time

  // now: Date; hhmm: "20:00". Returns a timestamp (ms) strictly after `now`.
  function nextReminderAt(now, hhmm = DEFAULT_TIME) {
    const m = /^(\d{1,2}):(\d{2})$/.exec(hhmm || "");
    const [h, min] = m ? [Number(m[1]), Number(m[2])] : [20, 0];
    const at = new Date(now);
    at.setHours(h, min, 0, 0);
    if (at.getTime() <= now.getTime()) at.setDate(at.getDate() + 1); // passed today -> tomorrow
    return at.getTime();
  }

  // "3 of 6 tasks left today" from GET /checklist/week, or null if it can't be read.
  function reminderText(week) {
    if (!week || !Array.isArray(week.habits) || !week.habits.length) return null;
    const i = week.days.indexOf(week.today);
    if (i < 0) return null;
    const left = week.habits.filter((h) => !h.days[i]).length;
    if (left === 0) return "Everything is ticked off today. Nice work!";
    return `${left} of ${week.habits.length} tasks left today.`;
  }

  const api = { nextReminderAt, reminderText, DEFAULT_TIME };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.JH = Object.assign(root.JH || {}, { reminder: api });
})(globalThis);
