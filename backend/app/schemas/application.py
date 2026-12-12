# Pydantic v2 schemas: what the API accepts (In/Update) and returns (Out).
# Kept separate from the SQLAlchemy models so the API shape can change without a migration.
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models import Platform, Status


class ApplicationCreate(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "company": "Razorpay",
                    "role": "Backend Engineer",
                    "platform": "linkedin",
                    "job_id": "4012345678",
                    "job_url": "https://www.linkedin.com/jobs/view/4012345678/",
                    "status": "applied",
                    "notes": "Referred by a college senior",
                },
                {
                    "company": "Zerodha",
                    "role": "SDE 1",
                    "status": "saved",
                    "not_applied_reason": "Waiting for my DSA prep to finish",
                },
            ]
        }
    )
    company: str = Field(min_length=1, max_length=200)
    role: str = Field(min_length=1, max_length=200)
    platform: Platform = Platform.OTHER
    job_id: str | None = Field(default=None, max_length=100)
    job_url: str | None = Field(default=None, max_length=500)
    # A new row is either a job you plan to apply to, or one you already applied to.
    status: Literal[Status.SAVED, Status.APPLIED] = Status.SAVED
    not_applied_reason: str | None = Field(default=None, max_length=500)
    follow_up_on: date | None = None
    notes: str | None = None


class ApplicationUpdate(BaseModel):
    # Every field is optional; only the ones sent are changed. Status is NOT here:
    # it changes only through the transitions endpoint, so the rules can't be skipped.
    company: str | None = Field(default=None, min_length=1, max_length=200)
    role: str | None = Field(default=None, min_length=1, max_length=200)
    platform: Platform | None = None
    job_id: str | None = Field(default=None, max_length=100)
    job_url: str | None = Field(default=None, max_length=500)
    not_applied_reason: str | None = Field(default=None, max_length=500)
    follow_up_on: date | None = None
    notes: str | None = None


class TransitionIn(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {"to_status": "interview"},
                {"to_status": "not_applied", "reason": "Needs 5+ years of experience"},
            ]
        }
    )
    to_status: Status
    reason: str | None = Field(default=None, max_length=500)


class RoundCreate(BaseModel):
    kind: str = Field(min_length=1, max_length=50)
    scheduled_at: datetime | None = None
    outcome: str | None = Field(default=None, max_length=200)


class RoundOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)  # build from SQLAlchemy objects
    id: int
    round_no: int
    kind: str
    scheduled_at: datetime | None
    outcome: str | None


class StatusChangeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    from_status: Status | None
    to_status: Status
    changed_at: datetime


class ApplicationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    company: str
    role: str
    platform: Platform
    job_id: str | None
    job_url: str | None
    status: Status
    not_applied_reason: str | None
    applied_at: datetime | None
    follow_up_on: date | None
    notes: str | None
    created_at: datetime
    updated_at: datetime


class ApplicationDetail(ApplicationOut):
    rounds: list[RoundOut]
    history: list[StatusChangeOut]


class ApplicationPage(BaseModel):
    items: list[ApplicationOut]
    total: int
    page: int
    size: int
