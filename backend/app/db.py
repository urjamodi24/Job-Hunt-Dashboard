# Database engine and per-request sessions.
from collections.abc import AsyncIterator

from fastapi import Request
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)


def make_engine(url: str) -> AsyncEngine:
    # pool_pre_ping: test a pooled connection before using it, so a dropped one is replaced.
    # pool_recycle: close connections older than 280 s, before managed MySQL's idle timeout.
    return create_async_engine(url, pool_pre_ping=True, pool_recycle=280)


def make_sessionmaker(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    # expire_on_commit=False: objects stay readable after commit. In async code, reloading
    # an expired attribute would need an await we can't do inside a Pydantic conversion.
    return async_sessionmaker(engine, expire_on_commit=False)


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    # One session per request, taken from the sessionmaker created in main.py's lifespan.
    # Tests replace this dependency to point at the test database.
    async with request.app.state.sessionmaker() as session:
        yield session
