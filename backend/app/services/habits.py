# "Today" in the user's time zone, the week grid, and streaks.
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Habit, HabitLog

# The suggested tasks (added only when the user clicks "Add suggested tasks").
# Minutes are starting guesses; the user edits them.
PRESETS: list[tuple[str, int]] = [
    ("DSA: 2 problems", 60),
    ("This week's topic", 45),
    ("Apply to 5-10 jobs", 45),
    ("Ask 2 people for referrals", 15),
    ("Speak out loud (mock answers)", 15),
    ("Revise yesterday's notes", 20),
]


def user_today(tz: str, now: datetime) -> date:
    """The user's calendar date. At 00:15 in Kolkata it's still yesterday in UTC."""
    return now.astimezone(ZoneInfo(tz)).date()


def utc_now() -> datetime:
    # A dependency, so tests can pretend it's 18:45 UTC (00:15 the next day in Kolkata).
    return datetime.now(UTC)


def monday_of(d: date) -> date:
    return d - timedelta(days=d.weekday())


# Gaps-and-islands: number each habit's done-days in order (ROW_NUMBER). Inside a run of
# consecutive days, date minus row number is the same value, so grouping by it gives one
# row per streak ("island") with its first day, last day and length.
#   days:  10 11 12   15 16      rn: 1 2 3   4 5      date - rn: 9 9 9   11 11
STREAKS_SQL = text("""
    WITH done AS (
        SELECT l.habit_id, l.log_date,
               ROW_NUMBER() OVER (PARTITION BY l.habit_id ORDER BY l.log_date) AS rn
        FROM habit_logs l
        JOIN habits h ON h.id = l.habit_id
        WHERE h.user_id = :user_id AND l.done = 1 AND l.log_date <= :today
    ),
    islands AS (
        SELECT habit_id, MAX(log_date) AS last_day, COUNT(*) AS length
        FROM done
        GROUP BY habit_id, DATE_SUB(log_date, INTERVAL rn DAY)
    )
    SELECT habit_id,
           MAX(length) AS best,
           -- The streak is still alive if it reaches today or yesterday.
           COALESCE(MAX(CASE WHEN last_day >= :yesterday THEN length END), 0) AS current
    FROM islands
    GROUP BY habit_id
""")


async def streaks(session: AsyncSession, user_id: int, today: date) -> dict[int, tuple[int, int]]:
    """habit_id -> (current, best)."""
    rows = await session.execute(
        STREAKS_SQL,
        {"user_id": user_id, "today": today, "yesterday": today - timedelta(days=1)},
    )
    return {r.habit_id: (int(r.current), int(r.best)) for r in rows}


async def week_ticks(
    session: AsyncSession, user_id: int, start: date
) -> dict[tuple[int, date], bool]:
    rows = await session.execute(
        select(HabitLog.habit_id, HabitLog.log_date, HabitLog.done)
        .join(Habit, Habit.id == HabitLog.habit_id)
        .where(
            Habit.user_id == user_id,
            HabitLog.log_date >= start,
            HabitLog.log_date < start + timedelta(days=7),
        )
    )
    return {(r.habit_id, r.log_date): bool(r.done) for r in rows}
