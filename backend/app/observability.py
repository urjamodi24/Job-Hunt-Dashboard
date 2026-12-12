# Logs as JSON, one line per request, tied together by a request id.
import logging
import time
from collections.abc import Awaitable, Callable

import structlog
from asgi_correlation_id import correlation_id
from fastapi import Request, Response

log = structlog.get_logger("api")


def configure_logging(level: str = "INFO") -> None:
    # JSON lines: a log service (Render, Loki, CloudWatch) can search by field, e.g.
    # request_id="..." or status>=500, instead of grepping free text.
    logging.basicConfig(format="%(message)s", level=level)
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.getLevelName(level)),
        logger_factory=structlog.PrintLoggerFactory(),
        # False keeps structlog.testing.capture_logs() working in tests; the cost is tiny.
        cache_logger_on_first_use=False,
    )


async def log_requests(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """One log line per request with its duration. Health probes are skipped (noise)."""
    start = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        if request.url.path not in ("/healthz", "/readyz", "/metrics"):
            log.info(
                "request",
                request_id=correlation_id.get(),
                method=request.method,
                path=request.url.path,
                status=status,
                duration_ms=round((time.perf_counter() - start) * 1000, 1),
                # Set by get_current_user_id; None for anonymous routes. Never the email.
                user_id=getattr(request.state, "user_id", None),
            )
