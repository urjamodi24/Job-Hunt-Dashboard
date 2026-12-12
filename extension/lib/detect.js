// Reads a job from the page using a site's selector config (sites/*.js).
// Takes a Document, so Node tests can run it on saved HTML fixtures.
(function (root) {
  const urls = typeof module !== "undefined" && module.exports ? require("./urls.js") : root.JH;

  function siteFor(href, sites) {
    const host = new URL(href).hostname.toLowerCase();
    return sites.find((s) => host === s.hostSuffix || host.endsWith("." + s.hostSuffix)) || null;
  }

  function firstText(doc, selectors) {
    for (const sel of selectors) {
      const el = doc.querySelector(sel);
      const text = el && el.textContent.replace(/\s+/g, " ").trim();
      if (text) return text;
    }
    return null;
  }

  // { company, role, job_url, job_id } on a job page, otherwise null ("not a job page").
  function readJob(doc, href, site) {
    if (!site) return null;
    const { url, jobId } = urls.normalise(href);
    if (!jobId) return null; // LinkedIn/Naukri job pages always have an id in the URL
    const role = firstText(doc, site.title);
    const company = firstText(doc, site.company);
    if (!role || !company) return null;
    return { company: company.slice(0, 200), role: role.slice(0, 200), job_url: url, job_id: jobId };
  }

  // True when the page shows that the application went through.
  function appliedConfirmed(doc, site) {
    if (!site) return false;
    if (site.applied.selectors.some((sel) => doc.querySelector(sel))) return true;
    const patterns = site.applied.text.map((t) => new RegExp(t, "i"));
    for (const sel of site.applied.containers) {
      for (const el of doc.querySelectorAll(sel)) {
        const text = el.textContent.replace(/\s+/g, " ").trim();
        if (patterns.some((p) => p.test(text))) return true;
      }
    }
    return false;
  }

  const api = { siteFor, readJob, appliedConfirmed };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.JH = Object.assign(root.JH || {}, { detect: api });
})(globalThis);
