# Shapes used only by the Chrome extension.
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models import Platform, Status
from app.schemas.auth import TokenOut
from app.services.job_urls import normalise, platform_for


class ExtensionSave(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "company": "Acme Technologies",
                    "role": "Backend Engineer (Python)",
                    "job_url": "https://www.linkedin.com/jobs/view/4012345678/?trackingId=abc",
                    "status": "applied",
                }
            ]
        }
    )
    company: str = Field(min_length=1, max_length=200)
    role: str = Field(min_length=1, max_length=200)
    job_url: str = Field(min_length=1, max_length=2000)
    job_id: str | None = Field(default=None, max_length=100)
    # "applied" when the extension saw the Easy Apply / Naukri "Applied" confirmation.
    status: Literal[Status.SAVED, Status.APPLIED] = Status.SAVED
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("job_url")
    @classmethod
    def valid_url(cls, v: str) -> str:
        # normalise raises ValueError for a non-http(s) URL; Pydantic turns that into a 422.
        if len(normalise(v)[0]) > 500:  # the column size, after tracking junk is stripped
            raise ValueError("Job URL is too long")
        return v

    def cleaned(self) -> dict[str, Any]:
        """The fields to save, with a clean URL and the job id/platform taken from it."""
        url, url_job_id = normalise(self.job_url)
        platform: Platform = platform_for(url)
        return {
            "company": self.company.strip(),
            "role": self.role.strip(),
            "platform": platform.value,
            "job_id": self.job_id or url_job_id,
            "job_url": url,
            "status": self.status.value,
            "notes": self.notes,
        }


class ExtensionTokens(TokenOut):
    # The extension can't read httpOnly cookies, so it gets the refresh token in the body
    # and keeps it in chrome.storage.local (only this extension can read that storage).
    refresh_token: str


class RefreshIn(BaseModel):
    refresh_token: str = Field(min_length=1, max_length=200)
