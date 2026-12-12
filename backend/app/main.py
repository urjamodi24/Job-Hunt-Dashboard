# Entry point for the API. Run from backend/: python -m uvicorn app.main:app --reload
import logging
import random
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from asgi_correlation_id import CorrelationIdMiddleware
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_fastapi_instrumentator import Instrumentator
from slowapi.errors import RateLimitExceeded

from app.config import settings
from app.db import make_engine, make_sessionmaker
from app.errors import register_error_handlers
from app.observability import configure_logging, log_requests
from app.ratelimit import limiter, rate_limited
from app.routers import applications, auth, dashboard, extension, habits, health
from app.services.idempotency import purge_expired

configure_logging(settings.log_level)
log = logging.getLogger(__name__)

if settings.sentry_dsn:
    import sentry_sdk

    # Unhandled errors (500s) go to Sentry with the stack trace and request id.
    # send_default_pii=False: no emails, cookies or IP addresses leave our server.
    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        environment=settings.app_env,
        send_default_pii=False,
        traces_sample_rate=0.0,  # errors only; tracing can be turned on later
    )


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # One engine (connection pool) for the whole process, created at startup...
    engine = make_engine(settings.database_url, settings.db_ssl)
    app.state.sessionmaker = make_sessionmaker(engine)
    try:
        # Housekeeping: idempotency keys only matter for 24 h. Every deploy/restart clears
        # the old ones; that's enough at this size, so there's no separate cron job yet.
        async with app.state.sessionmaker() as session:
            await purge_expired(session)
    except Exception:  # a database hiccup at boot must not stop the API from starting
        log.warning("Could not purge old idempotency keys", exc_info=True)
    yield
    # ...and closed cleanly at shutdown, so MySQL isn't left with dangling connections.
    await engine.dispose()


# The title shows up in the auto-generated docs at /docs.
app = FastAPI(
    title="Job Hunt Dashboard API",
    version="0.5.0",
    description=(
        "Track job applications from a web app and a Chrome extension. "
        'Every error has the shape `{"error": {"code", "message"}}`. '
        "Sign in with `POST /api/v1/auth/login`, then send `Authorization: Bearer <token>`."
    ),
    openapi_tags=[
        {"name": "auth", "description": "Register, log in, refresh (rotating cookie), log out"},
        {"name": "applications", "description": "Job applications, status moves, interview rounds"},
        {"name": "dashboard", "description": "Everything the Today page needs, in one call"},
        {"name": "extension", "description": "Idempotent saves and token login for the extension"},
        {"name": "habits", "description": "Daily checklist: habits, ticks, weekly grid, streaks"},
        {"name": "health", "description": "Liveness and readiness probes"},
    ],
    lifespan=lifespan,
)

# Browsers block calls from another origin (localhost:5173 -> :8000) unless we allow it.
app.add_middleware(
    CORSMiddleware,
    # An explicit list, never "*": browsers refuse to send cookies to a wildcard origin,
    # and a wildcard would let any website call the API with a user's cookie.
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,  # lets the browser send the refresh-token cookie
    allow_methods=["*"],
    allow_headers=["*"],
    # Let the browser's JavaScript read these response headers.
    expose_headers=["X-Request-ID", "Retry-After"],
)
register_error_handlers(app)

# Rate limits (slowapi): per-route limits are set with @limiter.limit(...) on the routes.
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, rate_limited)

# One log line per request (added before CorrelationIdMiddleware, so it runs inside it
# and can read the request id).
app.middleware("http")(log_requests)
# Reads X-Request-ID from the client (the extension and the web app send one) or makes a
# new one, and echoes it in the response, so a user's error report matches one log line.
app.add_middleware(CorrelationIdMiddleware, header_name="X-Request-ID")

# /metrics for Prometheus: request counts and latency per route, plus app/metrics.py.
Instrumentator(excluded_handlers=["/metrics", "/healthz", "/readyz"]).instrument(app).expose(
    app, endpoint="/metrics", include_in_schema=False
)

if settings.fault_rate > 0:
    # Chaos testing only (FAULT_RATE in .env). Simulates a flaky network for extension saves.
    @app.middleware("http")
    async def inject_faults(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if request.method != "POST" or request.url.path != "/api/v1/extension/applications":
            return await call_next(request)
        roll = random.random()
        unavailable = JSONResponse(
            {"error": {"code": "injected_fault", "message": "Injected failure"}}, status_code=503
        )
        if roll < settings.fault_rate / 2:
            return unavailable  # failed before saving
        if roll < settings.fault_rate:
            await call_next(request)  # saved and committed...
            return unavailable  # ...but the client never hears about it
        return await call_next(request)


app.include_router(health.router)
# /api/v1: a version prefix lets a future v2 change shapes without breaking the extension.
app.include_router(auth.router, prefix="/api/v1")
app.include_router(applications.router, prefix="/api/v1")
app.include_router(dashboard.router, prefix="/api/v1")
app.include_router(extension.router, prefix="/api/v1")
app.include_router(habits.router, prefix="/api/v1")
