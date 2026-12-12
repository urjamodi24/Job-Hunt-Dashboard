from datetime import UTC, datetime, timedelta

import jwt
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import settings
from app.models import RefreshToken, User
from tests.conftest import PASSWORD

AUTH = "/api/v1/auth"
CREDS = {"email": "urja@test.dev", "password": PASSWORD}


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def register(c: AsyncClient) -> dict:
    res = await c.post(f"{AUTH}/register", json=CREDS)
    assert res.status_code == 201, res.text
    return res.json()


def use_only_cookie(c: AsyncClient, raw: str) -> None:
    # Replace the client's cookie jar with exactly this refresh token.
    c.cookies.clear()
    c.cookies.set("refresh_token", raw, path="/api/v1/auth")


# ---------- register / login / me ----------


async def test_register_login_me(anon: AsyncClient) -> None:
    body = await register(anon)
    assert body["user"]["email"] == "urja@test.dev"
    assert "refresh_token" not in body  # only ever in the cookie

    res = await anon.post(f"{AUTH}/login", json={**CREDS, "email": "URJA@test.dev"})
    assert res.status_code == 200  # email is case-insensitive
    cookie = res.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie and "path=/api/v1/auth" in cookie

    me = await anon.get(f"{AUTH}/me", headers=bearer(res.json()["access_token"]))
    assert me.status_code == 200
    assert me.json()["email"] == "urja@test.dev"


async def test_only_hashes_are_stored(
    anon: AsyncClient, sm: async_sessionmaker[AsyncSession]
) -> None:
    await register(anon)
    async with sm() as s:
        pw_hash = await s.scalar(select(User.password_hash).where(User.email == CREDS["email"]))
        token_hash = await s.scalar(select(RefreshToken.token_hash))
    assert pw_hash is not None and pw_hash.startswith("$2b$")  # bcrypt, not the password
    assert token_hash is not None and len(token_hash) == 64  # SHA-256 hex
    assert token_hash != anon.cookies["refresh_token"]  # the raw token is never stored


async def test_duplicate_email_is_409(anon: AsyncClient) -> None:
    await register(anon)
    res = await anon.post(f"{AUTH}/register", json=CREDS)
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "email_taken"


async def test_short_password_rejected(anon: AsyncClient) -> None:
    res = await anon.post(f"{AUTH}/register", json={"email": "x@test.dev", "password": "short"})
    assert res.status_code == 422


async def test_wrong_password_and_unknown_email_look_the_same(anon: AsyncClient) -> None:
    await register(anon)
    wrong_pw = await anon.post(f"{AUTH}/login", json={**CREDS, "password": "not the password"})
    no_user = await anon.post(f"{AUTH}/login", json={**CREDS, "email": "nobody@test.dev"})
    assert wrong_pw.status_code == no_user.status_code == 401
    assert wrong_pw.json() == no_user.json()
    assert wrong_pw.json()["error"]["message"] == "Email or password is wrong"


# ---------- access tokens ----------


async def test_missing_and_garbage_tokens_are_401(anon: AsyncClient) -> None:
    assert (await anon.get(f"{AUTH}/me")).json()["error"]["code"] == "not_authenticated"
    res = await anon.get(f"{AUTH}/me", headers=bearer("not.a.jwt"))
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "invalid_token"


async def test_expired_access_token_is_401(anon: AsyncClient) -> None:
    user_id = (await register(anon))["user"]["id"]
    past = datetime.now(UTC) - timedelta(minutes=1)
    expired = jwt.encode({"sub": str(user_id), "exp": past}, settings.jwt_secret, "HS256")
    res = await anon.get(f"{AUTH}/me", headers=bearer(expired))
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "token_expired"


async def test_token_signed_with_another_secret_is_401(anon: AsyncClient) -> None:
    user_id = (await register(anon))["user"]["id"]
    exp = datetime.now(UTC) + timedelta(minutes=5)
    forged = jwt.encode({"sub": str(user_id), "exp": exp}, "x" * 40, "HS256")
    res = await anon.get(f"{AUTH}/me", headers=bearer(forged))
    assert res.json()["error"]["code"] == "invalid_token"


# ---------- refresh rotation ----------


async def test_refresh_rotates_the_token(anon: AsyncClient) -> None:
    await register(anon)
    first = anon.cookies["refresh_token"]

    res = await anon.post(f"{AUTH}/refresh")
    assert res.status_code == 200
    second = anon.cookies["refresh_token"]
    assert second != first  # a brand-new refresh token every time

    me = await anon.get(f"{AUTH}/me", headers=bearer(res.json()["access_token"]))
    assert me.status_code == 200


async def test_reusing_an_old_refresh_token_revokes_the_family(anon: AsyncClient) -> None:
    await register(anon)
    old = anon.cookies["refresh_token"]
    assert (await anon.post(f"{AUTH}/refresh")).status_code == 200
    newest = anon.cookies["refresh_token"]

    # Someone replays the old (already rotated) token: treat it as theft.
    use_only_cookie(anon, old)
    res = await anon.post(f"{AUTH}/refresh")
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "refresh_token_reused"

    # ...and the newest token from that login is now dead too.
    use_only_cookie(anon, newest)
    assert (await anon.post(f"{AUTH}/refresh")).status_code == 401


async def test_refresh_without_cookie_is_401(anon: AsyncClient) -> None:
    res = await anon.post(f"{AUTH}/refresh")
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "no_refresh_token"


async def test_expired_refresh_token_is_401(
    anon: AsyncClient, sm: async_sessionmaker[AsyncSession]
) -> None:
    await register(anon)
    async with sm() as s:
        row = await s.scalar(select(RefreshToken))
        assert row is not None
        row.expires_at = datetime(2000, 1, 1)
        await s.commit()
    res = await anon.post(f"{AUTH}/refresh")
    assert res.json()["error"]["code"] == "refresh_token_expired"


# ---------- logout ----------


async def test_logout_revokes_and_clears_cookie(anon: AsyncClient) -> None:
    await register(anon)
    token = anon.cookies["refresh_token"]

    res = await anon.post(f"{AUTH}/logout")
    assert res.status_code == 204
    assert "refresh_token=" in res.headers["set-cookie"]  # cookie cleared in the browser

    use_only_cookie(anon, token)  # even if someone kept a copy, it no longer works
    assert (await anon.post(f"{AUTH}/refresh")).status_code == 401


async def test_logout_without_cookie_still_succeeds(anon: AsyncClient) -> None:
    assert (await anon.post(f"{AUTH}/logout")).status_code == 204
