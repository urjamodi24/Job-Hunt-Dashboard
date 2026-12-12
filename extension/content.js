// Runs on LinkedIn and Naukri pages. It only READS the page: it answers the popup's
// "what job is this?" and reports when an application confirmation appears.
(function () {
  const site = JH.detect.siteFor(location.href, globalThis.JH_SITES || []);
  if (!site) return;

  const readJob = () => JH.detect.readJob(document, location.href, site);

  chrome.runtime.onMessage.addListener((msg, _sender, reply) => {
    if (msg.type === "readJob") reply({ job: readJob(), platform: site.platform });
  });

  // Auto-detect "applied". We only react when the confirmation APPEARS while this page is
  // open (false -> true). A job that already says "Applied" when you open it was applied
  // to some other day, so we don't stamp today's date on it.
  const before = new Map(); // job_url -> confirmed when first seen
  let timer = null;

  function check() {
    timer = null;
    const job = readJob();
    if (!job) return;
    const confirmed = JH.detect.appliedConfirmed(document, site);
    if (!before.has(job.job_url)) {
      before.set(job.job_url, confirmed);
      return;
    }
    if (confirmed && !before.get(job.job_url)) {
      before.set(job.job_url, true); // report once
      chrome.runtime.sendMessage({ type: "save", job, status: "applied", auto: true });
    }
  }

  // LinkedIn is a single-page app: the job changes without a page load, so watch the DOM.
  // Checks are throttled to one per second; reading a few selectors is cheap.
  new MutationObserver(() => {
    if (!timer) timer = setTimeout(check, 1000);
  }).observe(document.body, { childList: true, subtree: true });
  check();
})();
