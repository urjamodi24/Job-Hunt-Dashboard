# /api/v1/auth: register, login, refresh (with rotation), logout and "who am I".
# The token helpers (authenticate, store/consume/revoke refresh token) are shared with the
# Chrome extension's routes in extension.py, which send the refresh token in JSON instead.
import uuid
from datetime import timedelta

from fastapi import APIRouter, Cookie, Depends, Request, Response
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import get_session
from app.deps import get_current_user_id
from app.errors import ApiError
from app.models import RefreshToken, User, utcnow
from app.ratelimit import LOGINS_PER_IP, limiter
from app.schemas.auth import Credentials, SettingsIn, TokenOut, UserOut
from app.schemas.errors import RATE_LIMITED, err
from app.security import (
    create_access_token,
    hash_password,
    hash_token,
    new_refresh_token,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["auth"])
LOGIN_ERRORS = {
    401: err(
        "Wrong email or password (one message for both)",
        "invalid_credentials",
        "Email or password is wrong",
    ),
    **RATE_LIMITED,
}

COOKIE = "refresh_token"
COOKIE_PATH = "/api/v1/auth"  # the browser sends the cookie only to auth routes


def _set_cookie(response: Response, raw: str) -> None:
    response.set_cookie(
        COOKIE,
        raw,
        max_age=settings.refresh_token_days * 86400,
        httponly=True,  # JavaScript can't read it, so an XSS bug can't steal it
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        path=COOKIE_PATH,
    )


def _clear_cookie(response: Response) -> None:
    response.delete_cookie(COOKIE, path=COOKIE_PATH)


async def store_refresh_token(session: AsyncSession, user: User, family_id: str | None) -> str:
    """Save a new refresh token (its hash only) and commit. Returns the raw token."""
    # A new login starts a new family; a refresh continues the old one.
    raw, digest = new_refresh_token()
    session.add(
        RefreshToken(
            user_id=user.id,
            token_hash=digest,
            family_id=family_id or str(uuid.uuid4()),
            expires_at=utcnow() + timedelta(days=settings.refresh_token_days),
        )
    )
    await session.commit()
    return raw


def token_out(user: User) -> TokenOut:
    return TokenOut(
        access_token=create_access_token(user.id),
        expires_in=settings.access_token_minutes * 60,
        user=UserOut.model_validate(user),
    )


async def _issue_tokens(
    session: AsyncSession, response: Response, user: User, family_id: str | None = None
) -> TokenOut:
    _set_cookie(response, await store_refresh_token(session, user, family_id))
    return token_out(user)


async def _revoke_family(session: AsyncSession, family_id: str) -> None:
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )


async def authenticate(session: AsyncSession, body: Credentials) -> User:
    user = await session.scalar(select(User).where(User.email == body.email))
    # One message for "no such email" and "wrong password", so attackers can't
    # use the login form to find out who has an account.
    if not verify_password(body.password, user.password_hash if user else None):
        raise ApiError(401, "invalid_credentials", "Email or password is wrong")
    assert user is not None
    return user


async def consume_refresh_token(session: AsyncSession, raw: str | None) -> tuple[User, str]:
    """Check a refresh token and mark it used. Returns (user, family_id) for the next one."""
    if not raw:
        raise ApiError(401, "no_refresh_token", "Please sign in")

    # FOR UPDATE: two refreshes racing with the same token can't both succeed.
    row = await session.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw)).with_for_update()
    )
    if row is None:
        raise ApiError(401, "invalid_refresh_token", "Please sign in")

    if row.revoked_at is not None:
        # This token was already used once. Either the real user or a thief has the newer
        # one, and we can't tell which, so we end the whole login (every token in the family).
        await _revoke_family(session, row.family_id)
        await session.commit()  # commit the revocation BEFORE raising the error
        raise ApiError(401, "refresh_token_reused", "Please sign in again")

    if row.expires_at <= utcnow():
        raise ApiError(401, "refresh_token_expired", "Please sign in again")

    # Rotation: each refresh token works exactly once, then is replaced by a new one.
    row.revoked_at = utcnow()
    user = await session.get(User, row.user_id)
    if user is None:
        raise ApiError(401, "invalid_refresh_token", "Please sign in")
    return user, row.family_id


async def revoke_refresh_token(session: AsyncSession, raw: str | None) -> None:
    """End the login this token belongs to. Unknown tokens are ignored."""
    if not raw:
        return
    row = await session.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw))
    )
    if row is not None:
        await _revoke_family(session, row.family_id)
        await session.commit()


@router.post(
    "/register",
    response_model=TokenOut,
    status_code=201,
    responses={
        409: err(
            "Email already registered", "email_taken", "An account with this email already exists"
        )
    },
)
async def register(
    body: Credentials, response: Response, session: AsyncSession = Depends(get_session)
) -> TokenOut:
    user = User(email=body.email, password_hash=hash_password(body.password))
    session.add(user)
    try:
        await session.flush()
    except IntegrityError as exc:  # the UNIQUE index on email caught a duplicate
        await session.rollback()
        raise ApiError(409, "email_taken", "An account with this email already exists") from exc
    return await _issue_tokens(session, response, user)  # signed in straight away


@router.post("/login", response_model=TokenOut, responses=LOGIN_ERRORS)
@limiter.limit(LOGINS_PER_IP)
async def login(
    request: Request,
    body: Credentials,
    response: Response,
    session: AsyncSession = Depends(get_session),
) -> TokenOut:
    user = await authenticate(session, body)
    return await _issue_tokens(session, response, user)


@router.post("/refresh", response_model=TokenOut)
async def refresh(
    response: Response,
    refresh_token: str | None = Cookie(default=None),
    session: AsyncSession = Depends(get_session),
) -> TokenOut:
    # Note: on any error, cookie changes on `response` are discarded (the error handler
    # builds a new response), so a bad cookie simply keeps failing until logout or expiry.
    user, family_id = await consume_refresh_token(session, refresh_token)
    return await _issue_tokens(session, response, user, family_id=family_id)


@router.post("/logout", status_code=204)
async def logout(
    refresh_token: str | None = Cookie(default=None),
    session: AsyncSession = Depends(get_session),
) -> Response:
    # Works even with an expired access token: logging out should never fail.
    await revoke_refresh_token(session, refresh_token)
    response = Response(status_code=204)
    _clear_cookie(response)
    return response


@router.get("/me", response_model=UserOut)
async def me(
    user_id: int = Depends(get_current_user_id), session: AsyncSession = Depends(get_session)
) -> User:
    user = await session.get(User, user_id)
    if user is None:  # account deleted after the token was issued
        raise ApiError(401, "invalid_token", "Please sign in again")
    return user


@router.patch("/me", response_model=UserOut)
async def update_me(
    body: SettingsIn,
    user_id: int = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> User:
    """Change settings. Today that's the time zone used for the daily checklist."""
    user = await session.get(User, user_id)
    if user is None:
        raise ApiError(401, "invalid_token", "Please sign in again")
    user.timezone = body.timezone
    await session.commit()
    return user
