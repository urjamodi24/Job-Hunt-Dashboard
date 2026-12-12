# /api/v1/extension: what the Chrome extension calls.
# Saves are idempotent: the extension retries from an offline outbox, so the same save can
# arrive 2, 3 or 10 times. Every attempt carries the same Idempotency-Key, and only the
# first one changes the database. Later ones get the stored answer back.
import json
import uuid
from typing import Any

from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import get_current_user_id
from app.errors import ApiError
from app.metrics import EXTENSION_SAVES
from app.models import Application, IdempotencyKey, Platform, Status, utcnow
from app.ratelimit import LOGINS_PER_IP, SAVES_PER_USER, limiter, user_or_ip
from app.routers.auth import (
    authenticate,
    consume_refresh_token,
    revoke_refresh_token,
    store_refresh_token,
    token_out,
)
from app.schemas.application import ApplicationOut
from app.schemas.auth import Credentials
from app.schemas.errors import AUTH_ERRORS, RATE_LIMITED, err
from app.schemas.extension import ExtensionSave, ExtensionTokens, RefreshIn
from app.services.idempotency import find_key, request_hash
from app.services.transitions import apply_transition, record_change

router = APIRouter(prefix="/extension", tags=["extension"], responses=AUTH_ERRORS)

ATTEMPTS = 3  # a lost race is retried; by the 2nd try the winner's rows are visible


def _parse_key(raw: str) -> str:
    try:
        return str(uuid.UUID(raw))  # canonical lowercase form, so "ABC..." == "abc..."
    except ValueError as exc:
        raise ApiError(400, "bad_idempotency_key", "Idempotency-Key must be a UUID") from exc


async def _save_once(
    session: AsyncSession, user_id: int, key: str, digest: str, data: dict[str, Any]
) -> JSONResponse:
    stored = await find_key(session, user_id, key)
    if stored is not None:
        if stored.request_hash != digest:
            # Same key, different job: a client bug. Replaying would return the wrong job.
            EXTENSION_SAVES.labels(result="key_reused").inc()
            raise ApiError(422, "idempotency_key_reused", "This key was used for another job")
        EXTENSION_SAVES.labels(result="replayed").inc()
        return JSONResponse(
            json.loads(stored.response_json),
            status_code=stored.status_code,
            headers={"Idempotent-Replayed": "true"},
        )

    existing = None
    if data["job_id"]:
        existing = await session.scalar(
            select(Application)
            .where(
                Application.user_id == user_id,
                Application.platform == Platform(data["platform"]),
                Application.job_id == data["job_id"],
            )
            .with_for_update()
        )
    if existing is not None:
        # Saved earlier (manually, or from another device): never an error for the user.
        # If the extension has now seen the "Applied" confirmation, move saved -> applied.
        if existing.status == Status.SAVED and data["status"] == Status.APPLIED:
            await apply_transition(session, existing, Status.APPLIED, None)
        app, code = existing, 200
    else:
        app = Application(user_id=user_id, **data)
        if app.status == Status.APPLIED:
            app.applied_at = utcnow()
        session.add(app)
        await session.flush()  # the UNIQUE index may fire here if another request won
        record_change(session, app, None)
        code = 201

    await session.flush()  # run onupdate so updated_at below is the saved value
    body = ApplicationOut.model_validate(app).model_dump(mode="json")
    session.add(
        IdempotencyKey(
            user_id=user_id,
            idem_key=key,
            request_hash=digest,
            response_json=json.dumps(body),
            status_code=code,
        )
    )
    # One commit: the application (or its upgrade) and the key are saved together or not at all.
    await session.commit()
    EXTENSION_SAVES.labels(result="created" if code == 201 else "existing").inc()
    return JSONResponse(body, status_code=code)


@router.post(
    "/applications",
    response_model=ApplicationOut,
    status_code=201,
    responses={
        200: {"model": ApplicationOut, "description": "Already saved: the existing application"},
        400: err(
            "Idempotency-Key is not a UUID", "bad_idempotency_key", "Idempotency-Key must be a UUID"
        ),
        **RATE_LIMITED,
    },
)
@limiter.limit(SAVES_PER_USER, key_func=user_or_ip)
async def save_from_extension(
    request: Request,  # slowapi reads the caller from it
    body: ExtensionSave,
    idempotency_key: str = Header(alias="Idempotency-Key"),
    session: AsyncSession = Depends(get_session),
    user_id: int = Depends(get_current_user_id),
) -> JSONResponse:
    """Save a job from the extension. 201 = created, 200 = it was already saved.
    A repeat of the same Idempotency-Key replays the first answer (header Idempotent-Replayed)."""
    key = _parse_key(idempotency_key)
    data = body.cleaned()
    digest = request_hash(data)
    for attempt in range(ATTEMPTS):
        try:
            return await _save_once(session, user_id, key, digest, data)
        except (IntegrityError, OperationalError) as exc:
            # IntegrityError: a concurrent request inserted the same key or job first.
            # OperationalError: MySQL picked this transaction as a deadlock victim.
            # Either way, roll back and look again; the other request's rows are now visible.
            await session.rollback()
            if attempt == ATTEMPTS - 1:
                EXTENSION_SAVES.labels(result="conflict").inc()
                raise ApiError(409, "save_conflict", "Please try again") from exc
    raise AssertionError("unreachable")


@router.post("/auth/login", response_model=ExtensionTokens)
@limiter.limit(LOGINS_PER_IP)
async def extension_login(
    request: Request, body: Credentials, session: AsyncSession = Depends(get_session)
) -> ExtensionTokens:
    user = await authenticate(session, body)
    raw = await store_refresh_token(session, user, None)
    return ExtensionTokens(**token_out(user).model_dump(), refresh_token=raw)


@router.post("/auth/refresh", response_model=ExtensionTokens)
async def extension_refresh(
    body: RefreshIn, session: AsyncSession = Depends(get_session)
) -> ExtensionTokens:
    # Same rotation and reuse detection as the website's cookie refresh.
    user, family_id = await consume_refresh_token(session, body.refresh_token)
    raw = await store_refresh_token(session, user, family_id)
    return ExtensionTokens(**token_out(user).model_dump(), refresh_token=raw)


@router.post("/auth/logout", status_code=204)
async def extension_logout(body: RefreshIn, session: AsyncSession = Depends(get_session)) -> None:
    await revoke_refresh_token(session, body.refresh_token)
