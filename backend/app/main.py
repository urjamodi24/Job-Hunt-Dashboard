# Entry point for the API. Run from backend/: python -m uvicorn app.main:app --reload
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.db import make_engine, make_sessionmaker
from app.errors import register_error_handlers
from app.routers import applications, auth, dashboard, health


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # One engine (connection pool) for the whole process, created at startup...
    engine = make_engine(settings.database_url, settings.db_ssl)
    app.state.sessionmaker = make_sessionmaker(engine)
    yield
    # ...and closed cleanly at shutdown, so MySQL isn't left with dangling connections.
    await engine.dispose()


# The title shows up in the auto-generated docs at /docs.
app = FastAPI(title="Job Hunt Dashboard API", lifespan=lifespan)

# Browsers block calls from another origin (localhost:5173 -> :8000) unless we allow it.
app.add_middleware(
    CORSMiddleware,
    # An explicit list, never "*": browsers refuse to send cookies to a wildcard origin,
    # and a wildcard would let any website call the API with a user's cookie.
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,  # lets the browser send the refresh-token cookie
    allow_methods=["*"],
    allow_headers=["*"],
)
register_error_handlers(app)

app.include_router(health.router)
# /api/v1: a version prefix lets a future v2 change shapes without breaking the extension.
app.include_router(auth.router, prefix="/api/v1")
app.include_router(applications.router, prefix="/api/v1")
app.include_router(dashboard.router, prefix="/api/v1")
