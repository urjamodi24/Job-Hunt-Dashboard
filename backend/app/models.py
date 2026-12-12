# SQLAlchemy 2.0 typed models: each class is one table.
from datetime import UTC, date, datetime
from enum import StrEnum

from sqlalchemy import (
    CHAR,
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    # MySQL DATETIME has no time zone, so we always store naive UTC.
    return datetime.now(UTC).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class Status(StrEnum):
    SAVED = "saved"
    APPLIED = "applied"
    SCREENING = "screening"
    INTERVIEW = "interview"
    OFFER = "offer"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"
    NOT_APPLIED = "not_applied"


class Platform(StrEnum):
    LINKEDIN = "linkedin"
    NAUKRI = "naukri"
    OTHER = "other"


def _enum(e: type[StrEnum], name: str) -> Enum:
    # Store the lowercase values ("saved"), not the Python names ("SAVED").
    return Enum(e, name=name, values_callable=lambda x: [m.value for m in x])


class User(Base):
    # The first migration also seeded a demo row (id=1) with an unusable password;
    # it can never log in. Real users come from POST /api/v1/auth/register.
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True)  # stored lowercased
    password_hash: Mapped[str] = mapped_column(String(255))  # bcrypt, never the password
    # IANA name, e.g. "Asia/Kolkata". Decides when "today" starts for the daily checklist.
    timezone: Mapped[str] = mapped_column(
        String(64), default="Asia/Kolkata", server_default="Asia/Kolkata"
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class RefreshToken(Base):
    # One row per refresh token ever issued. We store only its SHA-256 hash, so a leaked
    # database can't be used to log in. Tokens from one login share a family_id, which lets
    # us cut off the whole chain if an old (already rotated) token is ever reused.
    __tablename__ = "refresh_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    token_hash: Mapped[str] = mapped_column(CHAR(64), unique=True)
    family_id: Mapped[str] = mapped_column(CHAR(36), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Application(Base):
    __tablename__ = "applications"
    __table_args__ = (
        # Same job saved twice (e.g. by the extension retrying) is rejected by the database.
        # MySQL allows many NULL job_ids, so manual entries without one never clash.
        UniqueConstraint("user_id", "platform", "job_id", name="uq_app_user_platform_job"),
        # Matches the list page query: WHERE user_id = ? AND status = ? ORDER BY updated_at.
        Index("ix_app_user_status_updated", "user_id", "status", "updated_at"),
        # For the Step 3 "follow up today" card.
        Index("ix_app_user_follow_up", "user_id", "follow_up_on"),
        # Step 3 dashboard: WHERE user_id = ? AND applied_at >= ? becomes one range scan.
        # See docs/perf/dashboard-explain.md for the measured before/after.
        Index("ix_app_user_applied", "user_id", "applied_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    company: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(200))
    platform: Mapped[Platform] = mapped_column(_enum(Platform, "platform"), default=Platform.OTHER)
    job_id: Mapped[str | None] = mapped_column(String(100))
    job_url: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[Status] = mapped_column(_enum(Status, "status"), default=Status.SAVED)
    not_applied_reason: Mapped[str | None] = mapped_column(String(500))
    applied_at: Mapped[datetime | None] = mapped_column(DateTime)
    follow_up_on: Mapped[date | None] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(Text)
    # Python-side timestamps, so the values are known without re-reading the row.
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    # lazy="raise": forgetting to load these explicitly is an error, not a hidden extra query.
    rounds: Mapped[list["InterviewRound"]] = relationship(
        order_by="InterviewRound.round_no", lazy="raise", passive_deletes=True
    )
    history: Mapped[list["StatusChange"]] = relationship(
        # Order by id, not changed_at: two moves in the same second would tie on time.
        order_by="StatusChange.id",
        lazy="raise",
        passive_deletes=True,
    )


class StatusChange(Base):
    # An append-only log of every status move: the timeline on the detail page.
    __tablename__ = "status_changes"
    __table_args__ = (Index("ix_status_changes_app_time", "application_id", "changed_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    from_status: Mapped[Status | None] = mapped_column(_enum(Status, "from_status"))
    to_status: Mapped[Status] = mapped_column(_enum(Status, "to_status"))
    changed_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class InterviewRound(Base):
    __tablename__ = "interview_rounds"

    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    round_no: Mapped[int]
    kind: Mapped[str] = mapped_column(String(50))  # e.g. "phone", "technical", "hr"
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime)
    outcome: Mapped[str | None] = mapped_column(String(200))


class IdempotencyKey(Base):
    # One row per Idempotency-Key the extension sent. Written in the SAME transaction as the
    # application it created, so "row saved" and "key remembered" can never disagree.
    # A retry with the same key replays response_json instead of inserting again.
    __tablename__ = "idempotency_keys"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    idem_key: Mapped[str] = mapped_column(CHAR(36), primary_key=True)  # a UUID
    request_hash: Mapped[str] = mapped_column(CHAR(64))  # SHA-256 of the normalised body
    response_json: Mapped[str] = mapped_column(Text)
    status_code: Mapped[int] = mapped_column(Integer)
    # Indexed so the 24-hour cleanup is a range delete, not a full scan.
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class Habit(Base):
    # One task on the daily checklist, e.g. "DSA: 2 problems".
    __tablename__ = "habits"
    __table_args__ = (Index("ix_habits_user_order", "user_id", "sort_order"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(100))
    time_estimate: Mapped[int | None] = mapped_column(Integer)  # minutes
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    # Archived habits keep their history (and streaks) but leave the checklist.
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class HabitLog(Base):
    # One row per habit per day that was ticked (done=True) or explicitly unticked.
    __tablename__ = "habit_logs"
    __table_args__ = (
        # One answer per habit per day: ticking twice updates the row, never adds one.
        UniqueConstraint("habit_id", "log_date", name="uq_habit_log_day"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    habit_id: Mapped[int] = mapped_column(ForeignKey("habits.id", ondelete="CASCADE"))
    log_date: Mapped[date] = mapped_column(Date)  # the day in the USER's time zone
    done: Mapped[bool] = mapped_column(Boolean, default=True)
