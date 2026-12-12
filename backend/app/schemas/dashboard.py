from datetime import date
from typing import Literal

from pydantic import BaseModel

from app.models import Platform, Status


class Kpis(BaseModel):
    applied: int  # jobs applied to in the range
    interviews: int  # moves into "interview" in the range (each round counts)
    offers: int
    # Share of jobs applied to in the range that got any reply. None when nothing was applied.
    response_rate: float | None


class StatusCount(BaseModel):
    status: Status
    count: int


class PlatformCount(BaseModel):
    platform: Platform
    count: int


class SeriesPoint(BaseModel):
    start: date  # first day of the bucket
    count: int


class Series(BaseModel):
    bucket: Literal["day", "week"]
    points: list[SeriesPoint]


class FollowUp(BaseModel):
    id: int
    company: str
    role: str
    status: Status
    days_waiting: int  # days since the status last changed


class FollowUps(BaseModel):
    total: int  # all that are due; `items` shows the 10 waiting longest
    items: list[FollowUp]


class Dashboard(BaseModel):
    range: Literal["7d", "30d", "90d"]
    start: date
    today: date
    total: int  # every application on the account, any status
    kpis: Kpis
    by_status: list[StatusCount]  # funnel order, zeros included
    by_platform: list[PlatformCount]  # every platform, zeros included
    series: Series
    follow_ups: FollowUps
    summary: str
