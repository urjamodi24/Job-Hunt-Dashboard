# Everything on the dashboard comes from exactly 4 SQL queries (a test enforces it):
#   1. applied + responded per day      (KPIs, chart, "this week vs last week")
#   2. interview / offer events in range (KPIs)
#   3. count per status and platform     (funnel, platform split)
#   4. follow-ups due, top 10 + total    (follow-up card)
# Each builder returns a SELECT, so scripts/explain_dashboard.py can EXPLAIN the same SQL.
from datetime import date, datetime, time, timedelta

from sqlalchemy import Select, and_, case, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Application, Platform, Status, StatusChange, utcnow
from app.schemas.dashboard import (
    Dashboard,
    FollowUp,
    FollowUps,
    Kpis,
    PlatformCount,
    Series,
    SeriesPoint,
    StatusCount,
)

RANGE_DAYS = {"7d": 7, "30d": 30, "90d": 90}
# Funnel order: how far a job got. The last three are ways it ended.
FUNNEL = [
    Status.SAVED,
    Status.APPLIED,
    Status.SCREENING,
    Status.INTERVIEW,
    Status.OFFER,
    Status.REJECTED,
    Status.WITHDRAWN,
    Status.NOT_APPLIED,
]
# "The company responded": the job moved out of applied to one of these (a rejection counts).
RESPONDED = [Status.SCREENING, Status.INTERVIEW, Status.OFFER, Status.REJECTED]
WAITING = [Status.APPLIED, Status.SCREENING]
FOLLOW_UP_AFTER_DAYS = 7


def daily_applied_stmt(user_id: int, since: datetime) -> Select:
    responded = exists().where(
        StatusChange.application_id == Application.id,
        StatusChange.from_status == Status.APPLIED,
        StatusChange.to_status.in_(RESPONDED),
    )
    day = func.date(Application.applied_at).label("day")
    return (
        select(
            day,
            func.count().label("applied"),
            func.sum(case((responded, 1), else_=0)).label("responded"),
        )
        # (user_id, applied_at) index turns this into one range scan.
        .where(Application.user_id == user_id, Application.applied_at >= since)
        .group_by(day)
    )


def events_stmt(user_id: int, since: datetime) -> Select:
    def moves_to(s: Status):
        return func.coalesce(func.sum(case((StatusChange.to_status == s, 1), else_=0)), 0)

    return (
        select(
            moves_to(Status.INTERVIEW).label("interviews"), moves_to(Status.OFFER).label("offers")
        )
        .select_from(StatusChange)
        .join(Application, Application.id == StatusChange.application_id)
        .where(Application.user_id == user_id, StatusChange.changed_at >= since)
    )


def status_counts_stmt(user_id: int) -> Select:
    return (
        # One GROUP BY over two columns gives both the funnel and the per-platform split.
        select(Application.status, Application.platform, func.count().label("n"))
        .where(Application.user_id == user_id)
        .group_by(Application.status, Application.platform)
    )


def follow_ups_stmt(user_id: int, now: datetime, today: date) -> Select:
    # When did the status last change? (Uses the (application_id, changed_at) index.)
    last_change = (
        select(func.max(StatusChange.changed_at))
        .where(StatusChange.application_id == Application.id)
        .correlate(Application)
        .scalar_subquery()
    )
    waiting = (
        select(
            Application.id,
            Application.company,
            Application.role,
            Application.status,
            Application.follow_up_on,
            func.coalesce(last_change, Application.created_at).label("last_change"),
        )
        .where(Application.user_id == user_id, Application.status.in_(WAITING))
        .subquery()
    )
    # "Ghosted" is never stored. It's computed here at read time, so it's always exactly
    # right for today and needs no nightly cron job that could fail or run late.
    due = or_(
        waiting.c.follow_up_on <= today,  # a reminder date you set has arrived
        and_(  # or: no reminder set, and no news for 7+ days
            waiting.c.follow_up_on.is_(None),
            waiting.c.last_change <= now - timedelta(days=FOLLOW_UP_AFTER_DAYS),
        ),
    )
    return (
        # COUNT(*) OVER (): total due in the same query as the top 10.
        select(waiting, func.count().over().label("total"))
        .where(due)
        .order_by(waiting.c.last_change)  # longest wait first
        .limit(10)
    )


def _summary(this_week: int, last_week: int) -> str:
    noun = "application" if this_week == 1 else "applications"
    diff = this_week - last_week
    if this_week == 0 and last_week == 0:
        return "No applications in the last two weeks. One today gets you going."
    if diff == 0:
        return f"{this_week} {noun} this week, the same as last week."
    word = "ahead of" if diff > 0 else "behind"
    return f"{this_week} {noun} this week, {abs(diff)} {word} last week."


def _series(per_day: dict[date, int], start: date, today: date, days: int) -> Series:
    if days <= 7:  # a week: one point per day
        points = [
            SeriesPoint(start=start + timedelta(d), count=per_day.get(start + timedelta(d), 0))
            for d in range(days)
        ]
        return Series(bucket="day", points=points)
    # Longer: one point per week, weeks starting Monday. Days before `start` aren't counted.
    week = start - timedelta(days=start.weekday())
    points = []
    while week <= today:
        n = sum(
            per_day.get(week + timedelta(d), 0) for d in range(7) if week + timedelta(d) >= start
        )
        points.append(SeriesPoint(start=week, count=n))
        week += timedelta(days=7)
    return Series(bucket="week", points=points)


async def build_dashboard(session: AsyncSession, user_id: int, range_key: str) -> Dashboard:
    # All dates are UTC for now; Step 7 decides the user's own time zone for "today".
    now = utcnow()
    today = now.date()
    days = RANGE_DAYS[range_key]
    start = today - timedelta(days=days - 1)  # the range includes today
    # Fetch at least 14 days so "this week vs last week" works even on the 7d range.
    window_start = min(start, today - timedelta(days=13))

    rows = (await session.execute(daily_applied_stmt(user_id, _midnight(window_start)))).all()
    per_day = {r.day: int(r.applied) for r in rows}
    applied = sum(int(r.applied) for r in rows if r.day >= start)
    responded = sum(int(r.responded) for r in rows if r.day >= start)

    ev = (await session.execute(events_stmt(user_id, _midnight(start)))).one()

    counts: dict[Status, int] = {}
    platforms: dict[Platform, int] = {}
    for r in await session.execute(status_counts_stmt(user_id)):
        counts[r.status] = counts.get(r.status, 0) + int(r.n)
        platforms[r.platform] = platforms.get(r.platform, 0) + int(r.n)

    due = (await session.execute(follow_ups_stmt(user_id, now, today))).all()

    this_week = sum(n for d, n in per_day.items() if d > today - timedelta(days=7))
    last_week = sum(
        n for d, n in per_day.items() if today - timedelta(days=14) < d <= today - timedelta(days=7)
    )
    return Dashboard(
        range=range_key,
        start=start,
        today=today,
        total=sum(counts.values()),
        kpis=Kpis(
            applied=applied,
            interviews=int(ev.interviews),
            offers=int(ev.offers),
            response_rate=round(responded / applied, 3) if applied else None,
        ),
        by_status=[StatusCount(status=s, count=counts.get(s, 0)) for s in FUNNEL],
        by_platform=[PlatformCount(platform=p, count=platforms.get(p, 0)) for p in Platform],
        series=_series(per_day, start, today, days),
        follow_ups=FollowUps(
            total=int(due[0].total) if due else 0,
            items=[
                FollowUp(
                    id=r.id,
                    company=r.company,
                    role=r.role,
                    status=r.status,
                    days_waiting=(today - r.last_change.date()).days,
                )
                for r in due
            ],
        ),
        summary=_summary(this_week, last_week),
    )


def _midnight(d: date) -> datetime:
    return datetime.combine(d, time.min)
