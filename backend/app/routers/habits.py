# /api/v1/habits and /api/v1/checklist: the daily checklist (Step 7).
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.dialects.mysql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import get_current_user_id
from app.errors import ApiError
from app.models import Habit, HabitLog, User
from app.schemas.errors import AUTH_ERRORS, NOT_FOUND, err
from app.schemas.habits import HabitCreate, HabitOut, HabitUpdate, LogIn, LogOut, Week, WeekRow
from app.services.habits import (
    PRESETS,
    monday_of,
    streaks,
    user_today,
    utc_now,
    week_ticks,
)

router = APIRouter(tags=["habits"], responses={**AUTH_ERRORS, **NOT_FOUND})


async def _owned(session: AsyncSession, habit_id: int, user_id: int) -> Habit:
    habit = await session.scalar(
        select(Habit).where(Habit.id == habit_id, Habit.user_id == user_id)
    )
    if habit is None:
        raise ApiError(404, "not_found", "Habit not found")  # also for other users' habits
    return habit


async def _today(session: AsyncSession, user_id: int, now: datetime) -> tuple[date, str]:
    tz = await session.scalar(select(User.timezone).where(User.id == user_id)) or "Asia/Kolkata"
    return user_today(tz, now), tz


@router.get("/habits", response_model=list[HabitOut])
async def list_habits(
    include_archived: bool = False,
    session: AsyncSession = Depends(get_session),
    user_id: int = Depends(get_current_user_id),
) -> list[Habit]:
    stmt = select(Habit).where(Habit.user_id == user_id)
    if not include_archived:
        stmt = stmt.where(Habit.active.is_(True))
    return list(await session.scalars(stmt.order_by(Habit.sort_order, Habit.id)))


async def _next_order(session: AsyncSession, user_id: int) -> int:
    last = await session.scalar(select(func.max(Habit.sort_order)).where(Habit.user_id == user_id))
    return (last or 0) + 1


@router.post("/habits", response_model=HabitOut, status_code=201)
async def create_habit(
    body: HabitCreate,
    session: AsyncSession = Depends(get_session),
    user_id: int = Depends(get_current_user_id),
) -> Habit:
    order = body.sort_order if body.sort_order is not None else await _next_order(session, user_id)
    habit = Habit(
        user_id=user_id, name=body.name.strip(), time_estimate=body.time_estimate, sort_order=order
    )
    session.add(habit)
    await session.commit()
    return habit


@router.post("/habits/presets", response_model=list[HabitOut], status_code=201)
async def add_presets(
    session: AsyncSession = Depends(get_session),
    user_id: int = Depends(get_current_user_id),
) -> list[Habit]:
    """Add the suggested tasks. Only runs when the user clicks; names they have are skipped."""
    have = {
        n.lower() for n in await session.scalars(select(Habit.name).where(Habit.user_id == user_id))
    }
    order = await _next_order(session, user_id)
    added = []
    for name, minutes in PRESETS:
        if name.lower() not in have:
            added.append(Habit(user_id=user_id, name=name, time_estimate=minutes, sort_order=order))
            order += 1
    session.add_all(added)
    await session.commit()
    return added


@router.patch("/habits/{habit_id}", response_model=HabitOut)
async def update_habit(
    habit_id: int,
    body: HabitUpdate,
    session: AsyncSession = Depends(get_session),
    user_id: int = Depends(get_current_user_id),
) -> Habit:
    habit = await _owned(session, habit_id, user_id)
    for field, value in body.model_dump(exclude_unset=True).items():
        if value is None and field != "time_estimate":
            continue  # name/sort_order/active can't be cleared
        setattr(habit, field, value)
    await session.commit()
    return habit


@router.put(
    "/habits/{habit_id}/logs/{log_date}",
    response_model=LogOut,
    responses={
        422: err("The day hasn't started yet for you", "future_date", "Can't tick a future day")
    },
)
async def set_log(
    habit_id: int,
    log_date: date,
    body: LogIn,
    session: AsyncSession = Depends(get_session),
    user_id: int = Depends(get_current_user_id),
    now: datetime = Depends(utc_now),
) -> LogOut:
    """Tick or untick one day. PUT is idempotent: sending it twice leaves the same state."""
    await _owned(session, habit_id, user_id)
    today, _ = await _today(session, user_id, now)
    if log_date > today:
        raise ApiError(422, "future_date", "Can't tick a future day")
    # INSERT ... ON DUPLICATE KEY UPDATE: one statement, safe if two clicks race, because the
    # UNIQUE (habit_id, log_date) key decides between "insert" and "update".
    stmt = insert(HabitLog).values(habit_id=habit_id, log_date=log_date, done=body.done)
    await session.execute(stmt.on_duplicate_key_update(done=stmt.inserted.done))
    await session.commit()
    return LogOut(habit_id=habit_id, log_date=log_date, done=body.done)


@router.get("/checklist/week", response_model=Week)
async def checklist_week(
    start: date | None = Query(default=None, description="Any day of the week; snaps to Monday"),
    session: AsyncSession = Depends(get_session),
    user_id: int = Depends(get_current_user_id),
    now: datetime = Depends(utc_now),
) -> Week:
    today, tz = await _today(session, user_id, now)
    monday = monday_of(start or today)
    days = [monday + timedelta(days=i) for i in range(7)]
    habits = await list_habits(False, session, user_id)
    ticks = await week_ticks(session, user_id, monday)
    streak = await streaks(session, user_id, today)
    rows = []
    for h in habits:
        done = [ticks.get((h.id, d), False) for d in days]
        current, best = streak.get(h.id, (0, 0))
        rows.append(
            WeekRow(
                **HabitOut.model_validate(h).model_dump(),
                days=done,
                done_count=sum(done),
                current_streak=current,
                best_streak=best,
            )
        )
    return Week(start=monday, days=days, today=today, timezone=tz, habits=rows)
