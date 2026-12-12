# Rate limits with slowapi. Counters live in this process's memory: fine for one instance.
# With several instances each would count separately, so a shared store (Redis) is the
# next step (Limiter(storage_uri="redis://...")).
import math
import time

import jwt
from fastapi import Request
from fastapi.responses import JSONResponse
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app.config import settings
from app.security import decode_access_token


def user_or_ip(request: Request) -> str:
    """Limit signed-in calls per user (a shared office IP shouldn't block everyone)."""
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        try:
            return f"user:{decode_access_token(auth[7:])}"
        except jwt.PyJWTError:
            pass  # a bad token gets a 401 from the route anyway
    return f"ip:{get_remote_address(request)}"


limiter = Limiter(key_func=get_remote_address, enabled=settings.rate_limit_enabled)

SAVES_PER_USER = "60/minute"  # far above a person clicking "save"; stops runaway loops
LOGINS_PER_IP = "10/minute"  # slows down password guessing


async def rate_limited(request: Request, exc: Exception) -> JSONResponse:
    """429 in the standard error shape, with Retry-After so clients know when to retry."""
    assert isinstance(exc, RateLimitExceeded)
    retry_after = 60
    current = getattr(request.state, "view_rate_limit", None)
    if current is not None:
        reset_at, _ = limiter.limiter.get_window_stats(current[0], *current[1])
        retry_after = max(1, math.ceil(reset_at - time.time()))
    return JSONResponse(
        {"error": {"code": "rate_limited", "message": "Too many requests, slow down"}},
        status_code=429,
        headers={"Retry-After": str(retry_after)},
    )
