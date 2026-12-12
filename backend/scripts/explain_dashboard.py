"""Print EXPLAIN ANALYZE for the 4 dashboard queries, exactly as the API builds them.

Run from backend/ after seeding:
    python -m scripts.explain_dashboard --email seed@example.test --range 90d

EXPLAIN ANALYZE really runs each query and reports actual rows and time per step.
Timings vary from run to run and machine to machine; compare plans, and run it a few times.
"""

import argparse
import asyncio
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.dialects import mysql
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.config import settings
from app.models import User, utcnow
from app.services.dashboard import (
    RANGE_DAYS,
    _midnight,
    daily_applied_stmt,
    events_stmt,
    follow_ups_stmt,
    status_counts_stmt,
)


async def main(email: str, range_key: str) -> None:
    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    now = utcnow()
    today = now.date()
    start = today - timedelta(days=RANGE_DAYS[range_key] - 1)
    window = _midnight(min(start, today - timedelta(days=13)))
    async with engine.connect() as conn:
        user_id = (await conn.execute(select(User.id).where(User.email == email))).scalar_one()
        queries = {
            "1. applied + responded per day": daily_applied_stmt(user_id, window),
            "2. interview / offer events": events_stmt(user_id, _midnight(start)),
            "3. count per status and platform": status_counts_stmt(user_id),
            "4. follow-ups due": follow_ups_stmt(user_id, now, today),
        }
        for name, stmt in queries.items():
            # Render the real values into the SQL so MySQL can EXPLAIN it as-is.
            sql = str(stmt.compile(dialect=mysql.dialect(), compile_kwargs={"literal_binds": True}))
            plan = (await conn.exec_driver_sql("EXPLAIN ANALYZE " + sql)).scalar_one()
            print(f"### {name}\n\n```sql\n{sql}\n```\n\n```\n{plan}\n```\n")
    await engine.dispose()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--email", default="seed@example.test")
    p.add_argument("--range", default="90d", choices=list(RANGE_DAYS))
    args = p.parse_args()
    asyncio.run(main(args.email, args.range))
