# Shared FastAPI dependencies.
import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.errors import ApiError
from app.security import decode_access_token

# auto_error=False: we raise our own 401 so it uses the standard error shape.
_bearer = HTTPBearer(auto_error=False)


async def get_current_user_id(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> int:
    # Step 2: read "Authorization: Bearer <access token>" instead of the old user-1 stub.
    # Routes didn't change, because every query was already scoped by this user id.
    if creds is None:
        raise ApiError(401, "not_authenticated", "Please sign in")
    try:
        return decode_access_token(creds.credentials)
    except jwt.ExpiredSignatureError as exc:
        # A distinct code tells the frontend "refresh and retry", not "log in again".
        raise ApiError(401, "token_expired", "Your session expired") from exc
    except jwt.PyJWTError as exc:
        raise ApiError(401, "invalid_token", "Please sign in again") from exc
