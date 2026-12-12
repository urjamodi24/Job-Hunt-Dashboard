# Job URL clean-up, so the same job always has the same URL and job id.
# The extension has a JavaScript copy of these rules (extension/lib/urls.js); both are tested.
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from app.models import Platform

# Query parameters that only track where a click came from. They change on every visit.
TRACKING = {"trackingid", "refid", "src", "sid", "xid", "fbclid", "gclid", "ebp", "lipi"}
LINKEDIN_VIEW = re.compile(r"/jobs/view/(?:[^/]*?-)?(\d+)")
NAUKRI_LISTING = re.compile(r"/job-listings-.*?-(\d{6,})/?$")


def platform_for(url: str) -> Platform:
    host = (urlsplit(url).hostname or "").lower()
    if host == "linkedin.com" or host.endswith(".linkedin.com"):
        return Platform.LINKEDIN
    if host == "naukri.com" or host.endswith(".naukri.com"):
        return Platform.NAUKRI
    return Platform.OTHER


def normalise(url: str) -> tuple[str, str | None]:
    """Return (clean URL, job id or None). Raises ValueError for non-http(s) URLs."""
    parts = urlsplit(url.strip())
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("Job URL must start with http:// or https://")
    platform = platform_for(url)
    query = dict(parse_qsl(parts.query))

    if platform == Platform.LINKEDIN:
        # A search page (/jobs/search/?currentJobId=123) and /jobs/view/123 are the same job.
        m = LINKEDIN_VIEW.search(parts.path)
        job_id = m.group(1) if m else query.get("currentJobId")
        if job_id and job_id.isdigit():
            return f"https://www.linkedin.com/jobs/view/{job_id}/", job_id
    if platform == Platform.NAUKRI:
        m = NAUKRI_LISTING.search(parts.path)
        if m:
            return f"https://www.naukri.com{parts.path.rstrip('/')}", m.group(1)

    kept = [
        (k, v)
        for k, v in parse_qsl(parts.query)
        if k.lower() not in TRACKING and not k.lower().startswith("utm_")
    ]
    # No fragment (#...): it never changes which page the server sends.
    return urlunsplit(
        (parts.scheme, parts.netloc.lower(), parts.path or "/", urlencode(kept), "")
    ), None
