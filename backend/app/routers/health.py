# Two probes, split on purpose:
# /healthz = "is the process alive?" (never touches the DB, so a DB outage doesn't restart it)
# /readyz  = "can it serve traffic?" (checks MySQL, so the host stops sending requests if not)
import asyncio

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import get_session
from app.errors import ApiError

router = APIRouter(tags=["health"])


@router.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok", "env": settings.app_env}


@router.get("/readyz")
async def readyz(session: AsyncSession = Depends(get_session)) -> dict[str, str]:
    try:
        # 1 s timeout: a hung database should fail the probe quickly, not hang it.
        await asyncio.wait_for(session.execute(text("SELECT 1")), timeout=1.0)
    except Exception as exc:
        raise ApiError(503, "db_unavailable", "Database is not reachable") from exc
    return {"status": "ready"}
