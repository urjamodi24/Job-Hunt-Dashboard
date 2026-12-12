# Request ids, request logs, metrics and rate limits (Step 5).
import uuid

from httpx import AsyncClient
from structlog.testing import capture_logs

from tests.conftest import PASSWORD

EXT = "/api/v1/extension/applications"
JOB = {"company": "Acme", "role": "BE", "job_url": "https://www.linkedin.com/jobs/view/77/"}


async def test_request_id_is_echoed_or_created(client: AsyncClient) -> None:
    rid = str(uuid.uuid4())
    res = await client.get("/api/v1/applications", headers={"X-Request-ID": rid})
    assert res.headers["X-Request-ID"] == rid
    made = (await client.get("/api/v1/applications")).headers["X-Request-ID"]
    assert uuid.UUID(made)  # a fresh id when the client didn't send one


async def test_one_log_line_per_request(client: AsyncClient) -> None:
    rid = str(uuid.uuid4())
    with capture_logs() as logs:
        await client.get("/api/v1/applications", headers={"X-Request-ID": rid})
    [line] = [entry for entry in logs if entry["event"] == "request"]
    assert line["request_id"] == rid
    assert line["path"] == "/api/v1/applications"
    assert line["status"] == 200
    assert line["duration_ms"] >= 0
    assert isinstance(line["user_id"], int)
    assert "email" not in line


async def test_health_probes_are_not_logged(anon: AsyncClient) -> None:
    with capture_logs() as logs:
        await anon.get("/healthz")
    assert not [e for e in logs if e["event"] == "request"]


async def test_metrics_include_extension_saves(client: AsyncClient) -> None:
    await client.post(EXT, json=JOB, headers={"Idempotency-Key": str(uuid.uuid4())})
    text = (await client.get("/metrics")).text
    assert 'extension_saves_total{result="created"}' in text
    assert "http_requests_total" in text


async def test_dashboard_histogram(client: AsyncClient) -> None:
    await client.get("/api/v1/dashboard?range=7d")
    text = (await client.get("/metrics")).text
    assert 'dashboard_query_seconds_count{range="7d"}' in text


async def test_login_is_limited_per_ip(anon: AsyncClient) -> None:
    creds = {"email": "rl@test.dev", "password": PASSWORD}
    await anon.post("/api/v1/auth/register", json=creds)
    codes = [(await anon.post("/api/v1/auth/login", json=creds)).status_code for _ in range(11)]
    assert codes[:10] == [200] * 10
    assert codes[10] == 429


async def test_saves_are_limited_per_user(client: AsyncClient, other_client: AsyncClient) -> None:
    for i in range(60):
        res = await client.post("/api/v1/applications", json={"company": f"C{i}", "role": "R"})
        assert res.status_code == 201
    res = await client.post("/api/v1/applications", json={"company": "C60", "role": "R"})
    assert res.status_code == 429
    assert res.json()["error"]["code"] == "rate_limited"
    assert 1 <= int(res.headers["Retry-After"]) <= 60
    # Another user on the same IP isn't affected: the limit is per user.
    ok = await other_client.post("/api/v1/applications", json={"company": "X", "role": "R"})
    assert ok.status_code == 201
