from datetime import datetime
from zoneinfo import available_timezones

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Credentials(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [{"email": "you@example.com", "password": "a long passphrase"}]
        }
    )
    # A simple shape check; a real "does this inbox exist" check needs a confirmation email.
    email: str = Field(max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    # 10+ characters: length beats complexity rules. bcrypt only reads the first 72 bytes.
    password: str = Field(min_length=10, max_length=72)

    @field_validator("email")
    @classmethod
    def normalise_email(cls, v: str) -> str:
        # "Urja@Gmail.com" and "urja@gmail.com" are the same account.
        return v.strip().lower()

    @field_validator("password")
    @classmethod
    def fits_bcrypt(cls, v: str) -> str:
        if len(v.encode()) > 72:
            raise ValueError("Password is too long")
        return v


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    timezone: str
    created_at: datetime


class SettingsIn(BaseModel):
    # An IANA zone name such as "Asia/Kolkata" or "Europe/London".
    timezone: str = Field(max_length=64)

    @field_validator("timezone")
    @classmethod
    def known_zone(cls, v: str) -> str:
        if v not in available_timezones():
            raise ValueError("Unknown time zone")
        return v


class TokenOut(BaseModel):
    # The access token goes in the JSON body (the app keeps it in memory).
    # The refresh token is NOT here: it's only in the httpOnly cookie.
    access_token: str
    token_type: str = "bearer"
    expires_in: int  # seconds
    user: UserOut
