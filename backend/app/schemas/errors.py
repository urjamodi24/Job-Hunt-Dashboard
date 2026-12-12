# The error shape every route returns, documented once so /docs shows it.
from typing import Any

from pydantic import BaseModel


class ErrorDetail(BaseModel):
    code: str  # stable, for code: "not_found", "rate_limited", ...
    message: str  # for people


class ErrorOut(BaseModel):
    error: ErrorDetail


def err(description: str, code: str, message: str) -> dict[str, Any]:
    """One entry for FastAPI's `responses=`: model + an example body."""
    return {
        "model": ErrorOut,
        "description": description,
        "content": {"application/json": {"example": {"error": {"code": code, "message": message}}}},
    }


AUTH_ERRORS: dict[int | str, dict[str, Any]] = {
    401: err("Not signed in, or the access token expired", "token_expired", "Your session expired"),
    422: err(
        "The body or query failed validation", "validation_error", "body.role: Field required"
    ),
}
NOT_FOUND = {404: err("No such row for this user", "not_found", "Application not found")}
RATE_LIMITED = {
    429: err("Too many requests (see Retry-After)", "rate_limited", "Too many requests, slow down")
}
