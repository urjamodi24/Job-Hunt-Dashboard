# Database engine and per-request sessions.
import ssl
from collections.abc import AsyncIterator
from typing import Any

import certifi
from fastapi import Request
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)


def connect_args(use_ssl: bool) -> dict[str, Any]:
    # Hosted MySQL (TiDB Cloud) only accepts TLS. aiomysql takes an SSLContext; certifi's CA
    # bundle works the same on Windows, Linux and inside Docker. Local Docker MySQL: no TLS.
    if not use_ssl:
        return {}
    return {"ssl": ssl.create_default_context(cafile=certifi.where())}


def make_engine(url: str, use_ssl: bool = False) -> AsyncEngine:
    # pool_pre_ping: test a pooled connection before using it, so a dropped one is replaced.
    # pool_recycle: close connections older than 280 s, before managed MySQL's idle timeout.
    return create_async_engine(
        url, pool_pre_ping=True, pool_recycle=280, connect_args=connect_args(use_ssl)
    )


def make_sessionmaker(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    # expire_on_commit=False: objects stay readable after commit. In async code, reloading
    # an expired attribute would need an await we can't do inside a Pydantic conversion.
    return async_sessionmaker(engine, expire_on_commit=False)


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    # One session per request, taken from the sessionmaker created in main.py's lifespan.
    # Tests replace this dependency to point at the test database.
    async with request.app.state.sessionmaker() as session:
        yield session
