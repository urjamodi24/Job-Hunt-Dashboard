const test = require("node:test");
const assert = require("node:assert/strict");
const { nextReminderAt, reminderText } = require("../lib/reminder.js");

const at = (y, mo, d, h, mi) => new Date(y, mo - 1, d, h, mi, 0, 0);

test("later today if the time hasn't passed", () => {
  assert.equal(nextReminderAt(at(2026, 12, 13, 9, 0), "20:00"), at(2026, 12, 13, 20, 0).getTime());
});

test("tomorrow if the time has passed (or is right now)", () => {
  assert.equal(nextReminderAt(at(2026, 12, 13, 20, 0), "20:00"), at(2026, 12, 14, 20, 0).getTime());
  assert.equal(nextReminderAt(at(2026, 12, 13, 23, 59), "08:30"), at(2026, 12, 14, 8, 30).getTime());
});

test("month end rolls over", () => {
  assert.equal(nextReminderAt(at(2026, 12, 31, 21, 0), "20:00"), at(2027, 1, 1, 20, 0).getTime());
});

test("bad input falls back to 8 PM", () => {
  assert.equal(nextReminderAt(at(2026, 12, 13, 9, 0), "soon"), at(2026, 12, 13, 20, 0).getTime());
});

test("reminder text counts today's unticked tasks", () => {
  const week = {
    days: ["2026-12-07", "2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11", "2026-12-12", "2026-12-13"],
    today: "2026-12-13",
    habits: [
      { days: [0, 0, 0, 0, 0, 0, 1].map(Boolean) },
      { days: [0, 0, 0, 0, 0, 0, 0].map(Boolean) },
      { days: [0, 0, 0, 0, 0, 0, 0].map(Boolean) },
    ],
  };
  assert.equal(reminderText(week), "2 of 3 tasks left today.");
  week.habits.forEach((h) => (h.days[6] = true));
  assert.match(reminderText(week), /Everything is ticked off/);
  assert.equal(reminderText({ days: [], today: "x", habits: [] }), null);
});
