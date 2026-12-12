# The status workflow lives here, in one place, instead of being spread across routes.
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import ApiError
from app.models import Application, Status, StatusChange, utcnow

# Which statuses each status may move to. Anything not listed (offer, rejected,
# withdrawn, not_applied) is final. "interview" -> "interview" means another round.
ALLOWED: dict[Status, set[Status]] = {
    Status.SAVED: {Status.APPLIED, Status.NOT_APPLIED, Status.WITHDRAWN},
    Status.APPLIED: {Status.SCREENING, Status.INTERVIEW, Status.REJECTED, Status.WITHDRAWN},
    Status.SCREENING: {Status.INTERVIEW, Status.REJECTED, Status.WITHDRAWN},
    Status.INTERVIEW: {Status.INTERVIEW, Status.OFFER, Status.REJECTED, Status.WITHDRAWN},
}


def record_change(session: AsyncSession, app: Application, old: Status | None) -> None:
    # Added to the same session, so it commits (or rolls back) together with the update.
    session.add(StatusChange(application_id=app.id, from_status=old, to_status=app.status))


async def apply_transition(
    session: AsyncSession, app: Application, to_status: Status, reason: str | None
) -> None:
    """Validate and apply one status move. The caller commits."""
    if to_status not in ALLOWED.get(app.status, set()):
        # 409 Conflict: the request is well-formed but clashes with the row's current state.
        raise ApiError(409, "illegal_transition", f"Cannot move from {app.status} to {to_status}")
    if to_status == Status.NOT_APPLIED:
        if not reason or not reason.strip():
            raise ApiError(422, "reason_required", "Give a reason for not applying")
        app.not_applied_reason = reason.strip()
    if to_status == Status.APPLIED:
        app.applied_at = utcnow()

    old = app.status
    app.status = to_status
    record_change(session, app, old)
