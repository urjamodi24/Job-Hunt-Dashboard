# The extension's save endpoint: idempotency, duplicates and races.
import asyncio
import uuid
from datetime import timedelta

from httpx import AsyncClient
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import Application, IdempotencyKey, StatusChange, utcnow
from app.services.idempotency import purge_expired

URL = "/api/v1/extension/applications"
JOB = {
    "company": "Acme",
    "role": "Backend Engineer",
    "job_url": "https://www.linkedin.com/jobs/view/4012345678/?trackingId=abc&refId=x",
}


def key() -> dict[str, str]:
    return {"Idempotency-Key": str(uuid.uuid4())}


async def count(sm: async_sessionmaker[AsyncSession], model: type) -> int:
    async with sm() as s:
        return await s.scalar(select(func.count()).select_from(model)) or 0


async def test_create_normalises_url_and_job_id(client: AsyncClient) -> None:
    res = await client.post(URL, json=JOB, headers=key())
    assert res.status_code == 201
    body = res.json()
    assert body["job_url"] == "https://www.linkedin.com/jobs/view/4012345678/"
    assert body["job_id"] == "4012345678"
    assert body["platform"] == "linkedin"
    assert body["status"] == "saved"
    assert "Idempotent-Replayed" not in res.headers


async def test_same_key_same_body_replays(
    client: AsyncClient, sm: async_sessionmaker[AsyncSession]
) -> None:
    h = key()
    first = await client.post(URL, json=JOB, headers=h)
    again = await client.post(URL, json=JOB, headers=h)
    assert again.status_code == first.status_code == 201
    assert again.json() == first.json()
    assert again.headers["Idempotent-Replayed"] == "true"
    assert await count(sm, Application) == 1
    assert await count(sm, StatusChange) == 1  # no second "created" history row


async def test_tracking_params_dont_change_the_request(client: AsyncClient) -> None:
    h = key()
    await client.post(URL, json=JOB, headers=h)
    other_tracking = {**JOB, "job_url": "https://linkedin.com/jobs/view/4012345678?refId=zzz"}
    res = await client.post(URL, json=other_tracking, headers=h)
    assert res.headers.get("Idempotent-Replayed") == "true"


async def test_same_key_different_body_is_422(client: AsyncClient) -> None:
    h = key()
    await client.post(URL, json=JOB, headers=h)
    res = await client.post(URL, json={**JOB, "role": "Other role"}, headers=h)
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "idempotency_key_reused"


async def test_missing_or_bad_key(client: AsyncClient) -> None:
    assert (await client.post(URL, json=JOB)).status_code == 422
    res = await client.post(URL, json=JOB, headers={"Idempotency-Key": "not-a-uuid"})
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "bad_idempotency_key"


async def test_duplicate_job_with_new_key_returns_existing(client: AsyncClient) -> None:
    first = await client.post(URL, json=JOB, headers=key())
    second = await client.post(URL, json=JOB, headers=key())
    assert second.status_code == 200  # never an error for the user
    assert second.json()["id"] == first.json()["id"]


async def test_applied_confirmation_upgrades_a_saved_job(
    client: AsyncClient, sm: async_sessionmaker[AsyncSession]
) -> None:
    saved = await client.post(URL, json=JOB, headers=key())
    applied = await client.post(URL, json={**JOB, "status": "applied"}, headers=key())
    assert applied.status_code == 200
    assert applied.json()["id"] == saved.json()["id"]
    assert applied.json()["status"] == "applied"
    assert applied.json()["applied_at"] is not None
    assert await count(sm, StatusChange) == 2  # created + saved -> applied


async def test_manual_entry_then_extension_save(client: AsyncClient) -> None:
    manual = await client.post(
        "/api/v1/applications",
        json={"company": "Acme", "role": "BE", "platform": "linkedin", "job_id": "4012345678"},
    )
    res = await client.post(URL, json=JOB, headers=key())
    assert res.status_code == 200
    assert res.json()["id"] == manual.json()["id"]


async def test_concurrent_same_key_creates_one_row(
    client: AsyncClient, sm: async_sessionmaker[AsyncSession]
) -> None:
    h = key()
    results = await asyncio.gather(*(client.post(URL, json=JOB, headers=h) for _ in range(5)))
    assert {r.status_code for r in results} == {201}
    assert len({r.json()["id"] for r in results}) == 1
    assert await count(sm, Application) == 1
    assert await count(sm, IdempotencyKey) == 1


async def test_concurrent_different_keys_same_job_creates_one_row(
    client: AsyncClient, sm: async_sessionmaker[AsyncSession]
) -> None:
    results = await asyncio.gather(*(client.post(URL, json=JOB, headers=key()) for _ in range(5)))
    assert sorted(r.status_code for r in results) == [200, 200, 200, 200, 201]
    assert len({r.json()["id"] for r in results}) == 1
    assert await count(sm, Application) == 1


async def test_other_users_job_is_not_shared(
    client: AsyncClient, other_client: AsyncClient
) -> None:
    mine = await client.post(URL, json=JOB, headers=key())
    theirs = await other_client.post(URL, json=JOB, headers=key())
    assert theirs.status_code == 201
    assert theirs.json()["id"] != mine.json()["id"]


async def test_same_key_from_two_users_is_independent(
    client: AsyncClient, other_client: AsyncClient
) -> None:
    h = key()
    assert (await client.post(URL, json=JOB, headers=h)).status_code == 201
    res = await other_client.post(URL, json={**JOB, "role": "Different"}, headers=h)
    assert res.status_code == 201  # keys are per user, so no clash and no leak


async def test_expired_keys_are_purged_and_reusable(
    client: AsyncClient, sm: async_sessionmaker[AsyncSession]
) -> None:
    h = key()
    await client.post(URL, json=JOB, headers=h)
    async with sm() as s:
        await s.execute(update(IdempotencyKey).values(created_at=utcnow() - timedelta(hours=25)))
        await s.commit()
    # An expired key is forgotten: a different body with it is accepted, not a 422.
    other = {**JOB, "job_url": "https://www.linkedin.com/jobs/view/999/"}
    res = await client.post(URL, json=other, headers=h)
    assert res.status_code == 201
    async with sm() as s:
        await s.execute(update(IdempotencyKey).values(created_at=utcnow() - timedelta(hours=25)))
        await s.commit()
        assert await purge_expired(s) == 1
    assert await count(sm, IdempotencyKey) == 0


async def test_requires_login(anon: AsyncClient) -> None:
    assert (await anon.post(URL, json=JOB, headers=key())).status_code == 401


async def test_extension_login_refresh_logout(anon: AsyncClient) -> None:
    creds = {"email": "ext@test.dev", "password": "correct horse battery"}
    await anon.post("/api/v1/auth/register", json=creds)
    anon.cookies.clear()  # the extension never uses cookies
    login = await anon.post("/api/v1/extension/auth/login", json=creds)
    assert login.status_code == 200
    first = login.json()["refresh_token"]

    refreshed = await anon.post("/api/v1/extension/auth/refresh", json={"refresh_token": first})
    assert refreshed.status_code == 200
    second = refreshed.json()["refresh_token"]
    assert second != first  # rotated

    # Reusing the old token ends the whole login, like the website's cookie flow.
    reuse = await anon.post("/api/v1/extension/auth/refresh", json={"refresh_token": first})
    assert reuse.json()["error"]["code"] == "refresh_token_reused"
    dead = await anon.post("/api/v1/extension/auth/refresh", json={"refresh_token": second})
    assert dead.status_code == 401

    again = (await anon.post("/api/v1/extension/auth/login", json=creds)).json()
    out = await anon.post(
        "/api/v1/extension/auth/logout", json={"refresh_token": again["refresh_token"]}
    )
    assert out.status_code == 204
    after = await anon.post(
        "/api/v1/extension/auth/refresh", json={"refresh_token": again["refresh_token"]}
    )
    assert after.status_code == 401
