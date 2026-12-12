"""Fill one user's account with realistic fake applications, for demos and performance tests.

Run from backend/:
    python -m scripts.seed --email seed@example.test --count 10000
    python -m scripts.seed --email seed@example.test --delete     # remove that user + data

If the email has no account yet, one is created that can't log in (its password hash is "!").
Uses DATABASE_URL from .env, so this writes to your dev database, never the test one.
"""

import argparse
import asyncio
import random
from datetime import timedelta

from faker import Faker
from sqlalchemy import delete, insert, select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.config import settings
from app.models import Application, Platform, Status, StatusChange, User, utcnow

fake = Faker()
ROLES = ["Backend Engineer", "SDE 1", "Python Developer", "Data Engineer", "Full Stack Developer"]
# Roughly how a real search ends up (weights out of 100).
FINAL = {
    Status.SAVED: 15,
    Status.APPLIED: 35,
    Status.SCREENING: 10,
    Status.INTERVIEW: 10,
    Status.OFFER: 3,
    Status.REJECTED: 20,
    Status.WITHDRAWN: 4,
    Status.NOT_APPLIED: 3,
}
# The path each final status took after "applied" (one legal route through ALLOWED).
PATHS = {
    Status.APPLIED: [],
    Status.SCREENING: [Status.SCREENING],
    Status.INTERVIEW: [Status.SCREENING, Status.INTERVIEW],
    Status.OFFER: [Status.INTERVIEW, Status.OFFER],
    Status.REJECTED: [Status.REJECTED],
    Status.WITHDRAWN: [Status.WITHDRAWN],
}


async def get_or_create_user(s: AsyncSession, email: str) -> int:
    user_id = await s.scalar(select(User.id).where(User.email == email))
    if user_id is None:
        user = User(email=email, password_hash="!")
        s.add(user)
        await s.flush()
        user_id = user.id
    return user_id


async def seed(email: str, count: int) -> None:
    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    now = utcnow()
    async with AsyncSession(engine) as s:
        user_id = await get_or_create_user(s, email)
        rows, plans = [], []
        for i in range(count):
            final = random.choices(list(FINAL), weights=list(FINAL.values()))[0]
            created = now - timedelta(days=random.uniform(0, 180))
            applied = None
            if final not in (Status.SAVED, Status.NOT_APPLIED):
                applied = min(created + timedelta(days=random.uniform(0, 5)), now)
            rows.append(
                {
                    "user_id": user_id,
                    "company": fake.company(),
                    "role": random.choice(ROLES),
                    "platform": random.choice(list(Platform)),
                    "job_id": f"seed-{i}",
                    "status": final,
                    "applied_at": applied,
                    "not_applied_reason": "Role closed" if final == Status.NOT_APPLIED else None,
                    "created_at": created,
                    "updated_at": applied or created,
                }
            )
            plans.append((f"seed-{i}", final, created, applied))

        # Bulk insert in chunks: one statement per 1,000 rows instead of 10,000 round trips.
        for start in range(0, len(rows), 1000):
            await s.execute(insert(Application), rows[start : start + 1000])

        ids = dict(
            (
                await s.execute(
                    select(Application.job_id, Application.id).where(Application.user_id == user_id)
                )
            ).all()
        )
        history = []
        for job_id, final, created, applied in plans:
            app_id = ids[job_id]
            if applied is None:  # saved, maybe later dropped
                history.append(_change(app_id, None, Status.SAVED, created))
                if final == Status.NOT_APPLIED:
                    history.append(
                        _change(app_id, Status.SAVED, final, created + timedelta(days=2))
                    )
                continue
            history.append(_change(app_id, None, Status.APPLIED, applied))
            prev, when = Status.APPLIED, applied
            for step in PATHS[final]:
                when = min(when + timedelta(days=random.uniform(1, 10)), now)
                history.append(_change(app_id, prev, step, when))
                prev = step
        for start in range(0, len(history), 2000):
            await s.execute(insert(StatusChange), history[start : start + 2000])
        await s.commit()
        print(f"Seeded {count} applications and {len(history)} status changes for {email}")
    await engine.dispose()


def _change(app_id: int, old: Status | None, new: Status, when) -> dict:
    return {"application_id": app_id, "from_status": old, "to_status": new, "changed_at": when}


async def remove(email: str) -> None:
    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    async with AsyncSession(engine) as s:
        user_id = await s.scalar(select(User.id).where(User.email == email))
        if user_id is None:
            print(f"No user {email}")
        else:
            # Applications first (their history and rounds cascade), then the user.
            n = (
                await s.execute(delete(Application).where(Application.user_id == user_id))
            ).rowcount
            await s.execute(delete(User).where(User.id == user_id))
            await s.commit()
            print(f"Deleted {email} and {n} applications")
    await engine.dispose()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--email", default="seed@example.test")
    p.add_argument("--count", type=int, default=10_000)
    p.add_argument("--delete", action="store_true", help="remove the user and all their data")
    args = p.parse_args()
    asyncio.run(remove(args.email) if args.delete else seed(args.email, args.count))
