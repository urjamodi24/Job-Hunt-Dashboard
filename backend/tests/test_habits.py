# Daily checklist: habits, idempotent ticks, the week grid, SQL streaks and time zones.
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta

import pytest
from httpx import AsyncClient

from app.main import app
from app.services.habits import PRESETS, utc_now

# 18:45 UTC on Sat 12 Dec = 00:15 on Sun 13 Dec in Kolkata (UTC+5:30).
NOW = datetime(2026, 12, 12, 18, 45, tzinfo=UTC)
KOLKATA_TODAY = date(2026, 12, 13)


@pytest.fixture(autouse=True)
def frozen_now() -> Iterator[None]:
    app.dependency_overrides[utc_now] = lambda: NOW
    yield
    app.dependency_overrides.pop(utc_now, None)


async def new_habit(c: AsyncClient, name: str = "DSA: 2 problems") -> int:
    res = await c.post("/api/v1/habits", json={"name": name, "time_estimate": 60})
    assert res.status_code == 201
    return res.json()["id"]


async def tick(c: AsyncClient, habit_id: int, d: date, done: bool = True) -> int:
    res = await c.put(f"/api/v1/habits/{habit_id}/logs/{d}", json={"done": done})
    return res.status_code


async def week(c: AsyncClient, start: date | None = None) -> dict:
    url = "/api/v1/checklist/week" + (f"?start={start}" if start else "")
    res = await c.get(url)
    assert res.status_code == 200
    return res.json()


async def test_create_list_and_archive(client: AsyncClient) -> None:
    a = await new_habit(client, "First")
    b = await new_habit(client, "Second")
    names = [h["name"] for h in (await client.get("/api/v1/habits")).json()]
    assert names == ["First", "Second"]  # sort_order follows creation
    await client.patch(f"/api/v1/habits/{a}", json={"active": False})
    assert [h["id"] for h in (await client.get("/api/v1/habits")).json()] == [b]
    all_ = (await client.get("/api/v1/habits?include_archived=true")).json()
    assert len(all_) == 2


async def test_presets_only_on_request_and_not_twice(client: AsyncClient) -> None:
    assert (await client.get("/api/v1/habits")).json() == []  # nothing is seeded by itself
    first = await client.post("/api/v1/habits/presets")
    assert [h["name"] for h in first.json()] == [name for name, _ in PRESETS]
    again = await client.post("/api/v1/habits/presets")
    assert again.json() == []
    assert len((await client.get("/api/v1/habits")).json()) == 6


async def test_tick_is_idempotent(client: AsyncClient) -> None:
    h = await new_habit(client)
    assert await tick(client, h, KOLKATA_TODAY) == 200
    assert await tick(client, h, KOLKATA_TODAY) == 200  # same request again: same state
    row = (await week(client))["habits"][0]
    assert row["days"][6] is True  # Sunday
    assert row["done_count"] == 1
    assert await tick(client, h, KOLKATA_TODAY, done=False) == 200
    assert (await week(client))["habits"][0]["done_count"] == 0


async def test_week_grid_monday_to_sunday(client: AsyncClient) -> None:
    h = await new_habit(client)
    for d in (date(2026, 12, 7), date(2026, 12, 9), date(2026, 12, 13)):  # Mon, Wed, Sun
        await tick(client, h, d)
    await tick(client, h, date(2026, 12, 6))  # Sunday of the previous week: not counted
    w = await week(client, start=date(2026, 12, 10))  # any day snaps to Monday
    assert w["start"] == "2026-12-07"
    assert w["days"][0] == "2026-12-07" and w["days"][6] == "2026-12-13"
    row = w["habits"][0]
    assert row["days"] == [True, False, True, False, False, False, True]
    assert row["done_count"] == 3


async def test_streaks_with_gaps(client: AsyncClient) -> None:
    h = await new_habit(client)
    t = KOLKATA_TODAY
    # Best run: 5 days (t-12 .. t-8). Gap. Current run: t-2, t-1 (today not ticked yet).
    for back in [12, 11, 10, 9, 8, 5, 2, 1]:
        await tick(client, h, t - timedelta(days=back))
    row = (await week(client))["habits"][0]
    assert row["best_streak"] == 5
    assert row["current_streak"] == 2  # still alive: it reaches yesterday
    await tick(client, h, t)
    assert (await week(client))["habits"][0]["current_streak"] == 3


async def test_broken_streak_is_zero_and_untick_breaks_it(client: AsyncClient) -> None:
    h = await new_habit(client)
    t = KOLKATA_TODAY
    for back in [4, 3]:
        await tick(client, h, t - timedelta(days=back))
    row = (await week(client))["habits"][0]
    assert (row["current_streak"], row["best_streak"]) == (0, 2)
    for back in [2, 1, 0]:
        await tick(client, h, t - timedelta(days=back))
    assert (await week(client))["habits"][0]["current_streak"] == 5
    await tick(client, h, t - timedelta(days=2), done=False)  # an untick splits the run
    row = (await week(client))["habits"][0]
    assert (row["current_streak"], row["best_streak"]) == (2, 2)


async def test_today_follows_the_users_time_zone(client: AsyncClient) -> None:
    h = await new_habit(client)
    # 00:15 Sunday in Kolkata: Sunday is "today", so it can be ticked...
    w = await week(client)
    assert w["today"] == "2026-12-13" and w["timezone"] == "Asia/Kolkata"
    assert await tick(client, h, KOLKATA_TODAY) == 200
    # ...but for a user in UTC it's still 18:45 on Saturday, so Sunday is in the future.
    me = await client.patch("/api/v1/auth/me", json={"timezone": "UTC"})
    assert me.json()["timezone"] == "UTC"
    assert (await week(client))["today"] == "2026-12-12"
    res = await client.put(f"/api/v1/habits/{h}/logs/{KOLKATA_TODAY}", json={"done": True})
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "future_date"


async def test_unknown_time_zone_is_rejected(client: AsyncClient) -> None:
    res = await client.patch("/api/v1/auth/me", json={"timezone": "Mars/Olympus"})
    assert res.status_code == 422


async def test_other_users_habits_are_404(client: AsyncClient, other_client: AsyncClient) -> None:
    h = await new_habit(client)
    assert await tick(other_client, h, KOLKATA_TODAY) == 404
    assert (await other_client.patch(f"/api/v1/habits/{h}", json={"name": "x"})).status_code == 404
    assert (await week(other_client))["habits"] == []
    assert (await other_client.get("/api/v1/habits")).json() == []


async def test_requires_login(anon: AsyncClient) -> None:
    assert (await anon.get("/api/v1/checklist/week")).status_code == 401
