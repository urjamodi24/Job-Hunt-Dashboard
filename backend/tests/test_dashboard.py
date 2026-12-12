from datetime import timedelta
from typing import Any

from httpx import AsyncClient
from sqlalchemy import event, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import Application, StatusChange, utcnow

API = "/api/v1/applications"
DASH = "/api/v1/dashboard"


async def create(client: AsyncClient, status: str = "applied", **kw: Any) -> int:
    res = await client.post(API, json={"company": "Acme", "role": "SDE", "status": status, **kw})
    assert res.status_code == 201, res.text
    return res.json()["id"]


async def move(client: AsyncClient, app_id: int, to: str) -> None:
    res = await client.post(f"{API}/{app_id}/transitions", json={"to_status": to})
    assert res.status_code == 200, res.text


async def age(sm: async_sessionmaker[AsyncSession], app_id: int, days: int) -> None:
    """Pretend this application was applied to, and last changed, `days` days ago."""
    then = utcnow() - timedelta(days=days)
    async with sm() as s:
        await s.execute(
            update(Application)
            .where(Application.id == app_id)
            .values(applied_at=then, created_at=then)
        )
        await s.execute(
            update(StatusChange)
            .where(StatusChange.application_id == app_id)
            .values(changed_at=then)
        )
        await s.commit()


async def dash(client: AsyncClient, range_: str = "30d") -> dict[str, Any]:
    res = await client.get(DASH, params={"range": range_})
    assert res.status_code == 200, res.text
    return res.json()


async def test_empty_account(client: AsyncClient) -> None:
    d = await dash(client)
    assert d["total"] == 0
    assert d["kpis"] == {"applied": 0, "interviews": 0, "offers": 0, "response_rate": None}
    assert [s["count"] for s in d["by_status"]] == [0] * 8
    assert d["follow_ups"] == {"total": 0, "items": []}
    assert d["series"]["bucket"] == "week"
    assert all(p["count"] == 0 for p in d["series"]["points"])
    assert d["summary"].startswith("No applications")


async def test_counts_funnel_and_response_rate(client: AsyncClient) -> None:
    await create(client, status="saved")
    await create(client, status="saved")
    a, b, _ = [await create(client) for _ in range(3)]
    await move(client, a, "interview")
    await move(client, b, "rejected")  # a rejection is still a response

    d = await dash(client)
    funnel = {s["status"]: s["count"] for s in d["by_status"]}
    assert [s["status"] for s in d["by_status"]][:5] == [
        "saved",
        "applied",
        "screening",
        "interview",
        "offer",
    ]
    assert funnel == {
        "saved": 2,
        "applied": 1,
        "screening": 0,
        "interview": 1,
        "offer": 0,
        "rejected": 1,
        "withdrawn": 0,
        "not_applied": 0,
    }
    assert d["kpis"] == {"applied": 3, "interviews": 1, "offers": 0, "response_rate": 0.667}
    assert d["total"] == 5


async def test_platform_split(client: AsyncClient) -> None:
    await create(client, platform="linkedin")
    await create(client, platform="linkedin", status="saved")
    await create(client, platform="naukri")
    d = await dash(client)
    assert {p["platform"]: p["count"] for p in d["by_platform"]} == {
        "linkedin": 2,
        "naukri": 1,
        "other": 0,
    }


async def test_withdrawing_is_not_a_response(client: AsyncClient) -> None:
    a = await create(client)
    await move(client, a, "withdrawn")
    assert (await dash(client))["kpis"]["response_rate"] == 0.0


async def test_range_filter(client: AsyncClient, sm: async_sessionmaker[AsyncSession]) -> None:
    old = await create(client)
    await age(sm, old, 40)
    await create(client)  # today

    assert (await dash(client, "30d"))["kpis"]["applied"] == 1
    assert (await dash(client, "90d"))["kpis"]["applied"] == 2
    week = await dash(client, "7d")
    assert week["series"]["bucket"] == "day" and len(week["series"]["points"]) == 7
    assert week["series"]["points"][-1]["count"] == 1  # today's application


async def test_invalid_range_is_422(client: AsyncClient) -> None:
    assert (await client.get(DASH, params={"range": "1y"})).status_code == 422


async def test_summary_compares_with_last_week(
    client: AsyncClient, sm: async_sessionmaker[AsyncSession]
) -> None:
    await create(client)
    await create(client)
    await age(sm, await create(client), 10)
    assert (await dash(client))["summary"] == "2 applications this week, 1 ahead of last week."


async def test_follow_ups_seven_day_rule(
    client: AsyncClient, sm: async_sessionmaker[AsyncSession]
) -> None:
    stale = await create(client, company="Stale Inc")
    await age(sm, stale, 8)  # no news for 8 days -> due
    await age(sm, await create(client, company="Recent"), 6)  # 6 days -> not yet
    await age(sm, await create(client, status="saved", company="Saved Co"), 30)  # not applied

    d = await dash(client)
    assert d["follow_ups"]["total"] == 1
    item = d["follow_ups"]["items"][0]
    assert item["company"] == "Stale Inc" and item["days_waiting"] == 8

    # Press "Follow up": snoozed for 7 days, so it leaves the list.
    res = await client.post(f"{API}/{stale}/follow-up")
    assert res.status_code == 200
    assert res.json()["follow_up_on"] == str((utcnow() + timedelta(days=7)).date())
    assert (await dash(client))["follow_ups"]["total"] == 0

    # When the reminder date arrives, it's due again.
    async with sm() as s:
        await s.execute(
            update(Application).where(Application.id == stale).values(follow_up_on=utcnow().date())
        )
        await s.commit()
    assert (await dash(client))["follow_ups"]["total"] == 1


async def test_follow_up_changes_only_follow_up_on(client: AsyncClient) -> None:
    app_id = await create(client)
    before = (await client.get(f"{API}/{app_id}")).json()
    after = (await client.post(f"{API}/{app_id}/follow-up")).json()
    assert after["updated_at"] == before["updated_at"]
    assert after["status"] == before["status"]


async def test_other_users_data_never_counted(
    client: AsyncClient, other_client: AsyncClient, sm: async_sessionmaker[AsyncSession]
) -> None:
    theirs = await create(other_client)
    await age(sm, theirs, 9)
    await create(other_client, status="saved")

    d = await dash(client)
    assert d["total"] == 0 and d["kpis"]["applied"] == 0 and d["follow_ups"]["total"] == 0
    assert (await client.post(f"{API}/{theirs}/follow-up")).status_code == 404


async def test_dashboard_uses_at_most_four_queries(
    client: AsyncClient, sm: async_sessionmaker[AsyncSession]
) -> None:
    for _ in range(5):
        await create(client)

    statements: list[str] = []

    def count(conn, cursor, statement, *args):  # noqa: ANN001 - SQLAlchemy event signature
        statements.append(statement)

    engine = sm.kw["bind"].sync_engine
    event.listen(engine, "before_cursor_execute", count)
    try:
        await dash(client, "90d")
    finally:
        event.remove(engine, "before_cursor_execute", count)

    # Ignore driver housekeeping (e.g. ROLLBACK); count real queries.
    queries = [s for s in statements if s.lstrip().upper().startswith("SELECT")]
    assert queries, "listener saw no queries: wrong engine?"  # guards against a false pass
    assert len(queries) <= 4, queries
    print(f"dashboard ran {len(queries)} queries")
