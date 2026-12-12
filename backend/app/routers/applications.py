# /api/v1/applications: CRUD, status transitions and interview rounds.
# Every query filters by user_id, so one user can never read or change another's rows.
from datetime import timedelta

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db import get_session
from app.deps import get_current_user_id
from app.errors import ApiError
from app.models import Application, InterviewRound, Status, utcnow
from app.ratelimit import SAVES_PER_USER, limiter, user_or_ip
from app.schemas.application import (
    ApplicationCreate,
    ApplicationDetail,
    ApplicationOut,
    ApplicationPage,
    ApplicationUpdate,
    RoundCreate,
    RoundOut,
    TransitionIn,
)
from app.schemas.errors import AUTH_ERRORS, NOT_FOUND, RATE_LIMITED, err
from app.services.dashboard import FOLLOW_UP_AFTER_DAYS
from app.services.transitions import ALLOWED, apply_transition, record_change

router = APIRouter(
    prefix="/applications", tags=["applications"], responses={**AUTH_ERRORS, **NOT_FOUND}
)


async def _get_owned(
    session: AsyncSession, app_id: int, user_id: int, lock: bool = False
) -> Application:
    stmt = select(Application).where(Application.id == app_id, Application.user_id == user_id)
    if lock:
        # SELECT ... FOR UPDATE: two status changes at once can't both read the old status.
        stmt = stmt.with_for_update()
    app = (await session.execute(stmt)).scalar_one_or_none()
    if app is None:
        # 404, not 403, for other users' rows: don't reveal that the id exists.
        raise ApiError(404, "not_found", "Application not found")
    return app


async def _commit(session: AsyncSession) -> None:
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise ApiError(409, "duplicate", "This job is already saved") from exc


@router.get("/transitions")
async def list_transitions() -> dict[str, list[str]]:
    # The UI reads this to show only legal "Move to" buttons. Declared before /{app_id}.
    return {k.value: sorted(v.value for v in vs) for k, vs in ALLOWED.items()}


@router.get("", response_model=ApplicationPage)
async def list_applications(
    status: Status | None = None,
    q: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    session: AsyncSession = Depends(get_session),
    user_id: int = Depends(get_current_user_id),
) -> ApplicationPage:
    stmt = select(Application).where(Application.user_id == user_id)
    if status:
        stmt = stmt.where(Application.status == status)
    if q:
        like = f"%{q}%"  # bound as a parameter, so this is safe from SQL injection
        stmt = stmt.where(or_(Application.company.ilike(like), Application.role.ilike(like)))

    total = await session.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = await session.scalars(
        stmt.order_by(Application.updated_at.desc(), Application.id.desc())
        .offset((page - 1) * size)
        .limit(size)
    )
    items = [ApplicationOut.model_validate(r) for r in rows]
    return ApplicationPage(items=items, total=total or 0, page=page, size=size)


@router.post(
    "",
    response_model=ApplicationOut,
    status_code=201,
    responses={
        **RATE_LIMITED,
        409: err("Same job already saved", "duplicate", "This job is already saved"),
    },
)
@limiter.limit(SAVES_PER_USER, key_func=user_or_ip)
async def create_application(
    request: Request,  # slowapi reads the caller from it
    body: ApplicationCreate,
    session: AsyncSession = Depends(get_session),
    user_id: int = Depends(get_current_user_id),
) -> Application:
    app = Application(user_id=user_id, **body.model_dump())
    if app.status == Status.APPLIED:
        app.applied_at = utcnow()
    session.add(app)
    try:
        await session.flush()  # get app.id for the history row
    except IntegrityError as exc:
        await session.rollback()
        raise ApiError(409, "duplicate", "This job is already saved") from exc
    record_change(session, app, None)  # history starts with "created as <status>"
    await _commit(session)
    return app


@router.get("/{app_id}", response_model=ApplicationDetail)
async def get_application(
    app_id: int,
    session: AsyncSession = Depends(get_session),
    user_id: int = Depends(get_current_user_id),
) -> Application:
    stmt = (
        select(Application)
        .where(Application.id == app_id, Application.user_id == user_id)
        # Load rounds and history in 2 extra queries now, instead of one per row later.
        .options(selectinload(Application.rounds), selectinload(Application.history))
    )
    app = (await session.execute(stmt)).scalar_one_or_none()
    if app is None:
        raise ApiError(404, "not_found", "Application not found")
    return app


@router.patch("/{app_id}", response_model=ApplicationOut)
async def update_application(
    app_id: int,
    body: ApplicationUpdate,
    session: AsyncSession = Depends(get_session),
    user_id: int = Depends(get_current_user_id),
) -> Application:
    app = await _get_owned(session, app_id, user_id)
    # exclude_unset: a field the client didn't send stays as it is.
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(app, field, value)
    await _commit(session)
    return app


@router.delete("/{app_id}", status_code=204)
async def delete_application(
    app_id: int,
    session: AsyncSession = Depends(get_session),
    user_id: int = Depends(get_current_user_id),
) -> Response:
    app = await _get_owned(session, app_id, user_id)
    await session.delete(app)  # rounds and history go too (ON DELETE CASCADE)
    await session.commit()
    return Response(status_code=204)


@router.post(
    "/{app_id}/transitions",
    response_model=ApplicationOut,
    responses={
        409: err(
            "Move not allowed from the current status",
            "illegal_transition",
            "Cannot move from saved to offer",
        )
    },
)
async def transition_application(
    app_id: int,
    body: TransitionIn,
    session: AsyncSession = Depends(get_session),
    user_id: int = Depends(get_current_user_id),
) -> Application:
    app = await _get_owned(session, app_id, user_id, lock=True)
    await apply_transition(session, app, body.to_status, body.reason)
    await session.commit()  # status update + history row commit together
    return app


@router.post("/{app_id}/follow-up", response_model=ApplicationOut)
async def snooze_follow_up(
    app_id: int,
    session: AsyncSession = Depends(get_session),
    user_id: int = Depends(get_current_user_id),
) -> Application:
    """The "Follow up" button: you nudged them, so remind me again in 7 days."""
    app = await _get_owned(session, app_id, user_id)
    # A Core UPDATE that writes only follow_up_on. Keeping updated_at as it is means a
    # reminder doesn't count as an edit, so the list's "recently changed" order stays put.
    await session.execute(
        update(Application)
        .where(Application.id == app_id, Application.user_id == user_id)
        .values(
            follow_up_on=utcnow().date() + timedelta(days=FOLLOW_UP_AFTER_DAYS),
            updated_at=Application.updated_at,
        )
        .execution_options(synchronize_session=False)
    )
    await session.commit()
    await session.refresh(app)  # re-read: the object in memory still has the old value
    return app


@router.post("/{app_id}/rounds", response_model=RoundOut, status_code=201)
async def add_round(
    app_id: int,
    body: RoundCreate,
    session: AsyncSession = Depends(get_session),
    user_id: int = Depends(get_current_user_id),
) -> InterviewRound:
    await _get_owned(session, app_id, user_id, lock=True)  # lock: round numbers stay unique
    last = await session.scalar(
        select(func.max(InterviewRound.round_no)).where(InterviewRound.application_id == app_id)
    )
    rnd = InterviewRound(application_id=app_id, round_no=(last or 0) + 1, **body.model_dump())
    session.add(rnd)
    await session.commit()
    return rnd
