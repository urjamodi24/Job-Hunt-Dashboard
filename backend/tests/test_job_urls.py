# URL clean-up rules. The extension's JS copy is tested against the same cases.
import pytest

from app.models import Platform
from app.services.job_urls import normalise, platform_for

CASES = [
    (
        "https://www.linkedin.com/jobs/view/4012345678/?trackingId=abc%3D%3D&refId=x",
        "https://www.linkedin.com/jobs/view/4012345678/",
        "4012345678",
    ),
    (
        "https://in.linkedin.com/jobs/view/backend-engineer-at-acme-4012345678?position=1",
        "https://www.linkedin.com/jobs/view/4012345678/",
        "4012345678",
    ),
    (
        "https://www.linkedin.com/jobs/collections/recommended/?currentJobId=4012345678",
        "https://www.linkedin.com/jobs/view/4012345678/",
        "4012345678",
    ),
    (
        "https://www.naukri.com/job-listings-backend-developer-acme-bengaluru-3-to-5-years-101224500123?src=jobsearchDesk&sid=1",
        "https://www.naukri.com/job-listings-backend-developer-acme-bengaluru-3-to-5-years-101224500123",
        "101224500123",
    ),
    (
        "https://Careers.Example.com/jobs/42?utm_source=x&team=platform#apply",
        "https://careers.example.com/jobs/42?team=platform",
        None,
    ),
]


@pytest.mark.parametrize(("raw", "clean", "job_id"), CASES)
def test_normalise(raw: str, clean: str, job_id: str | None) -> None:
    assert normalise(raw) == (clean, job_id)


def test_rejects_non_http() -> None:
    with pytest.raises(ValueError):
        normalise("javascript:alert(1)")


def test_platform_for() -> None:
    assert platform_for("https://in.linkedin.com/jobs/view/1") == Platform.LINKEDIN
    assert platform_for("https://www.naukri.com/x") == Platform.NAUKRI
    assert platform_for("https://notlinkedin.com/x") == Platform.OTHER
