import itertools
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import Application, Status, StatusChange
from app.services.transitions import ALLOWED

API = "/api/v1/applications"


async def create(client: AsyncClient, **overrides: Any) -> dict[str, Any]:
    body = {"company": "Acme", "role": "Backend Engineer", **overrides}
    res = await client.post(API, json=body)
    assert res.status_code == 201, res.text
    return res.json()


# ---------- CRUD ----------


async def test_create_saved_job(client: AsyncClient) -> None:
    app = await create(client, not_applied_reason="need referral")
    assert app["status"] == "saved"
    assert app["applied_at"] is None
    assert app["not_applied_reason"] == "need referral"


async def test_create_as_applied_sets_applied_at(client: AsyncClient) -> None:
    app = await create(client, status="applied")
    assert app["applied_at"] is not None


async def test_cannot_create_with_later_status(client: AsyncClient) -> None:
    res = await client.post(API, json={"company": "A", "role": "B", "status": "offer"})
    assert res.status_code == 422


async def test_validation_error_shape(client: AsyncClient) -> None:
    res = await client.post(API, json={})
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "validation_error"
    assert "company" in res.json()["error"]["message"]


async def test_list_filter_search_and_paging(client: AsyncClient) -> None:
    await create(client, company="Google")
    await create(client, company="Meta", status="applied")
    await create(client, company="Stripe", role="Data Engineer")

    everything = (await client.get(API)).json()
    assert everything["total"] == 3

    applied = (await client.get(API, params={"status": "applied"})).json()
    assert [a["company"] for a in applied["items"]] == ["Meta"]

    search = (await client.get(API, params={"q": "data"})).json()
    assert [a["company"] for a in search["items"]] == ["Stripe"]

    page2 = (await client.get(API, params={"size": 2, "page": 2})).json()
    assert page2["total"] == 3 and len(page2["items"]) == 1


async def test_get_detail_has_history_and_rounds(client: AsyncClient) -> None:
    app = await create(client, status="applied")
    await client.post(f"{API}/{app['id']}/transitions", json={"to_status": "interview"})
    for kind in ("phone", "technical"):
        res = await client.post(f"{API}/{app['id']}/rounds", json={"kind": kind})
        assert res.status_code == 201

    detail = (await client.get(f"{API}/{app['id']}")).json()
    assert [r["round_no"] for r in detail["rounds"]] == [1, 2]
    assert [h["to_status"] for h in detail["history"]] == ["applied", "interview"]


async def test_patch_changes_fields_but_not_status(client: AsyncClient) -> None:
    app = await create(client)
    res = await client.patch(f"{API}/{app['id']}", json={"notes": "ping Priya", "status": "offer"})
    assert res.status_code == 200
    assert res.json()["notes"] == "ping Priya"
    assert res.json()["status"] == "saved"  # status is ignored here; use /transitions


async def test_delete(client: AsyncClient) -> None:
    app = await create(client)
    assert (await client.delete(f"{API}/{app['id']}")).status_code == 204
    res = await client.get(f"{API}/{app['id']}")
    assert res.status_code == 404
    assert res.json()["error"]["code"] == "not_found"


async def test_duplicate_job_id_is_409(client: AsyncClient) -> None:
    await create(client, platform="linkedin", job_id="123")
    res = await client.post(
        API, json={"company": "Acme", "role": "x", "platform": "linkedin", "job_id": "123"}
    )
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "duplicate"


async def test_other_users_application_is_404(
    client: AsyncClient, other_client: AsyncClient
) -> None:
    # User A saves a job; user B (a real, separately signed-in account) tries to touch it.
    mine = await create(client, company="Secret")
    url = f"{API}/{mine['id']}"

    assert (await other_client.get(url)).status_code == 404
    assert (await other_client.patch(url, json={"notes": "hi"})).status_code == 404
    res = await other_client.post(f"{url}/transitions", json={"to_status": "applied"})
    assert res.status_code == 404
    assert (await other_client.delete(url)).status_code == 404
    assert (await other_client.get(API)).json()["total"] == 0  # not in B's list either

    assert (await client.get(url)).status_code == 200  # still there for A, unchanged


async def test_applications_need_login(anon: AsyncClient) -> None:
    res = await anon.get(API)
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "not_authenticated"


# ---------- Transitions ----------


async def test_transitions_endpoint_returns_allowed_map(client: AsyncClient) -> None:
    res = await client.get(f"{API}/transitions")
    assert res.json()["saved"] == ["applied", "not_applied", "withdrawn"]


async def test_illegal_transition_is_409(client: AsyncClient) -> None:
    app = await create(client)
    res = await client.post(f"{API}/{app['id']}/transitions", json={"to_status": "offer"})
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "illegal_transition"


async def test_not_applied_needs_reason(client: AsyncClient) -> None:
    app = await create(client)
    url = f"{API}/{app['id']}/transitions"
    res = await client.post(url, json={"to_status": "not_applied"})
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "reason_required"

    res = await client.post(url, json={"to_status": "not_applied", "reason": "role closed"})
    assert res.status_code == 200
    assert res.json()["not_applied_reason"] == "role closed"


async def test_mark_as_applied_sets_applied_at_and_writes_history(
    client: AsyncClient, sm: async_sessionmaker[AsyncSession]
) -> None:
    app = await create(client)
    res = await client.post(f"{API}/{app['id']}/transitions", json={"to_status": "applied"})
    assert res.status_code == 200
    assert res.json()["status"] == "applied"
    assert res.json()["applied_at"] is not None

    async with sm() as s:
        rows = (
            await s.scalars(
                select(StatusChange)
                .where(StatusChange.application_id == app["id"])
                .order_by(StatusChange.id)
            )
        ).all()
    assert [(r.from_status, r.to_status) for r in rows] == [
        (None, Status.SAVED),
        (Status.SAVED, Status.APPLIED),
    ]


@pytest.mark.parametrize(("from_s", "to_s"), list(itertools.product(Status, Status)))
async def test_every_transition_matches_allowed(
    client: AsyncClient, sm: async_sessionmaker[AsyncSession], from_s: Status, to_s: Status
) -> None:
    # Try all 8 x 8 moves: only the ones in ALLOWED may succeed, all others must be 409.
    app = await create(client)
    async with sm() as s:  # put the row straight into the starting status
        await s.execute(
            update(Application).where(Application.id == app["id"]).values(status=from_s)
        )
        await s.commit()

    res = await client.post(
        f"{API}/{app['id']}/transitions", json={"to_status": to_s, "reason": "test"}
    )
    expected = 200 if to_s in ALLOWED.get(from_s, set()) else 409
    assert res.status_code == expected, res.text

    async with sm() as s:  # a history row exists only when the move succeeded
        count = await s.scalar(
            select(func.count())
            .select_from(StatusChange)
            .where(StatusChange.application_id == app["id"])
        )
    assert count == (2 if expected == 200 else 1)
