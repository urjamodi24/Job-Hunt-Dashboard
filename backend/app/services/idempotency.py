# Idempotency keys: a retry of the same save returns the first answer instead of saving twice.
import hashlib
import json
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import IdempotencyKey, utcnow

# Long enough to cover the extension's whole retry schedule (dead-letter after 10 tries).
KEY_TTL = timedelta(hours=24)


def request_hash(payload: dict[str, Any]) -> str:
    # sort_keys: {"a":1,"b":2} and {"b":2,"a":1} are the same request.
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode()).hexdigest()


async def find_key(session: AsyncSession, user_id: int, key: str) -> IdempotencyKey | None:
    """The stored key, or None if it was never used or is older than KEY_TTL."""
    row = await session.scalar(
        select(IdempotencyKey).where(
            IdempotencyKey.user_id == user_id, IdempotencyKey.idem_key == key
        )
    )
    if row is not None and row.created_at < utcnow() - KEY_TTL:
        await session.delete(row)  # expired: forget it, so the key can be used again
        await session.flush()
        return None
    return row


async def purge_expired(session: AsyncSession, now: datetime | None = None) -> int:
    """Delete keys older than KEY_TTL and return how many. Uses ix_idempotency_keys_created_at.
    Called at startup; a scheduled job can call it later if the table grows."""
    cutoff = (now or utcnow()) - KEY_TTL
    result = await session.execute(delete(IdempotencyKey).where(IdempotencyKey.created_at < cutoff))
    await session.commit()
    return result.rowcount or 0
