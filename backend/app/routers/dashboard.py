# /api/v1/dashboard: one call that fills the whole "Today" page.
import time
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import get_current_user_id
from app.metrics import DASHBOARD_QUERY_SECONDS
from app.schemas.dashboard import Dashboard
from app.schemas.errors import AUTH_ERRORS
from app.services.dashboard import build_dashboard

router = APIRouter(tags=["dashboard"], responses=AUTH_ERRORS)


@router.get("/dashboard", response_model=Dashboard)
async def dashboard(
    # alias="range": the URL says ?range=30d, but `range` is a Python built-in name.
    range_: Literal["7d", "30d", "90d"] = Query("30d", alias="range"),
    session: AsyncSession = Depends(get_session),
    user_id: int = Depends(get_current_user_id),
) -> Dashboard:
    start = time.perf_counter()
    result = await build_dashboard(session, user_id, range_)
    DASHBOARD_QUERY_SECONDS.labels(range=range_).observe(time.perf_counter() - start)
    return result
