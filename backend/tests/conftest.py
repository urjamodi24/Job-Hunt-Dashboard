# Shared test setup: a real MySQL test database, migrated with Alembic, wiped before each test.
# Testing against real MySQL (not SQLite) catches MySQL-only behaviour like ENUMs and locks.
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.config import settings
from app.db import get_session
from app.main import app

TEST_URL = settings.test_database_url
BACKEND_DIR = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session", autouse=True)
def migrated_db() -> None:
    # Refuse to run against the real database: these tests delete every row.
    if not TEST_URL or TEST_URL == settings.database_url:
        pytest.exit("Set TEST_DATABASE_URL to a separate database (see .env.example)", 1)
    # Run the real migrations, so the tests also prove the migration works.
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", TEST_URL)
    command.upgrade(cfg, "head")


@pytest.fixture
async def sm() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    # NullPool: each test gets fresh connections on its own event loop.
    engine = create_async_engine(TEST_URL, poolclass=NullPool)
    async with engine.begin() as conn:
        for table in ("interview_rounds", "status_changes", "applications"):
            await conn.execute(text(f"DELETE FROM {table}"))
        await conn.execute(text("DELETE FROM users WHERE id <> 1"))  # keep the seeded user
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


@pytest.fixture
async def client(sm: async_sessionmaker[AsyncSession]) -> AsyncIterator[AsyncClient]:
    async def test_session() -> AsyncIterator[AsyncSession]:
        async with sm() as session:
            yield session

    # Swap the real DB session for the test one; the app code doesn't know the difference.
    app.dependency_overrides[get_session] = test_session
    # ASGITransport calls the app in-process: no server, no network.
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()
