from httpx import AsyncClient


async def test_healthz(client: AsyncClient) -> None:
    res = await client.get("/healthz")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


async def test_readyz_checks_database(client: AsyncClient) -> None:
    res = await client.get("/readyz")
    assert res.status_code == 200
    assert res.json() == {"status": "ready"}
