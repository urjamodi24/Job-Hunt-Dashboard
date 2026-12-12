# Daily checklist (Step 7) shapes.
from datetime import date

from pydantic import BaseModel, ConfigDict, Field


class HabitCreate(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"name": "DSA: 2 problems", "time_estimate": 60}]}
    )
    name: str = Field(min_length=1, max_length=100)
    time_estimate: int | None = Field(default=None, ge=1, le=600)  # minutes
    sort_order: int | None = Field(default=None, ge=0)


class HabitUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    time_estimate: int | None = Field(default=None, ge=1, le=600)
    sort_order: int | None = Field(default=None, ge=0)
    active: bool | None = None


class HabitOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    time_estimate: int | None
    sort_order: int
    active: bool


class LogIn(BaseModel):
    done: bool


class LogOut(BaseModel):
    habit_id: int
    log_date: date
    done: bool


class WeekRow(HabitOut):
    days: list[bool]  # Monday to Sunday
    done_count: int  # the "done (of 7)" column
    current_streak: int  # days in a row up to today (or yesterday, if today isn't ticked yet)
    best_streak: int


class Week(BaseModel):
    start: date  # Monday
    days: list[date]
    today: date  # in the user's time zone
    timezone: str
    habits: list[WeekRow]
