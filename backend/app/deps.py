# Shared FastAPI dependencies.
import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.errors import ApiError
from app.security import decode_access_token

# auto_error=False: we raise our own 401 so it uses the standard error shape.
_bearer = HTTPBearer(auto_error=False)


async def get_current_user_id(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> int:
    # Step 2: read "Authorization: Bearer <access token>" instead of the old user-1 stub.
    # Routes didn't change, because every query was already scoped by this user id.
    if creds is None:
        raise ApiError(401, "not_authenticated", "Please sign in")
    try:
        user_id = decode_access_token(creds.credentials)
    except jwt.ExpiredSignatureError as exc:
        # A distinct code tells the frontend "refresh and retry", not "log in again".
        raise ApiError(401, "token_expired", "Your session expired") from exc
    except jwt.PyJWTError as exc:
        raise ApiError(401, "invalid_token", "Please sign in again") from exc
    request.state.user_id = user_id  # for the request log line (app/observability.py)
    return user_id
