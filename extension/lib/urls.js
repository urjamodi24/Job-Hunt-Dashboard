// Job URL clean-up. A copy of backend/app/services/job_urls.py, tested with the same cases,
// so the popup shows the same URL and job id the server will store.
// Works as a classic script (content scripts, service worker) and in Node tests.
(function (root) {
  const TRACKING = new Set(["trackingid", "refid", "src", "sid", "xid", "fbclid", "gclid", "ebp", "lipi"]);
  const LINKEDIN_VIEW = /\/jobs\/view\/(?:[^/]*?-)?(\d+)/;
  const NAUKRI_LISTING = /\/job-listings-.*?-(\d{6,})\/?$/;

  function platformFor(url) {
    const host = new URL(url).hostname.toLowerCase();
    if (host === "linkedin.com" || host.endsWith(".linkedin.com")) return "linkedin";
    if (host === "naukri.com" || host.endsWith(".naukri.com")) return "naukri";
    return "other";
  }

  // Returns { url, jobId } or throws for a non-http(s) URL.
  function normalise(raw) {
    const u = new URL(raw.trim());
    if (u.protocol !== "http:" && u.protocol !== "https:") throw new Error("Not a web URL");
    const platform = platformFor(u.href);

    if (platform === "linkedin") {
      const m = LINKEDIN_VIEW.exec(u.pathname);
      const jobId = m ? m[1] : u.searchParams.get("currentJobId");
      if (jobId && /^\d+$/.test(jobId)) {
        return { url: `https://www.linkedin.com/jobs/view/${jobId}/`, jobId };
      }
    }
    if (platform === "naukri") {
      const m = NAUKRI_LISTING.exec(u.pathname);
      if (m) return { url: `https://www.naukri.com${u.pathname.replace(/\/+$/, "")}`, jobId: m[1] };
    }
    const kept = new URLSearchParams();
    for (const [k, v] of u.searchParams) {
      const key = k.toLowerCase();
      if (!TRACKING.has(key) && !key.startsWith("utm_")) kept.append(k, v);
    }
    const query = kept.toString();
    return { url: `${u.protocol}//${u.host.toLowerCase()}${u.pathname || "/"}${query ? "?" + query : ""}`, jobId: null };
  }

  const api = { normalise, platformFor };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.JH = Object.assign(root.JH || {}, api);
})(globalThis);
