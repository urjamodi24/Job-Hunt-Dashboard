// LinkedIn selectors. Sites change their HTML often, so these live in one config file:
// when detection breaks, this is the only file to edit. Each list is tried in order.
// The extension only READS the page; it never clicks or submits anything.
(function (root) {
  const site = {
    platform: "linkedin",
    hostSuffix: "linkedin.com",
    // Job title: signed-in job view, then the public (signed-out) job page.
    title: [
      ".job-details-jobs-unified-top-card__job-title h1",
      ".jobs-unified-top-card__job-title",
      "h1.top-card-layout__title",
    ],
    company: [
      ".job-details-jobs-unified-top-card__company-name a",
      ".job-details-jobs-unified-top-card__company-name",
      ".jobs-unified-top-card__company-name a",
      "a.topcard__org-name-link",
    ],
    // Signs that an Easy Apply was just submitted (or this job was applied to before).
    applied: {
      selectors: ["[data-test-modal-id='post-apply-modal']", "#post-apply-modal"],
      containers: [".artdeco-modal", ".artdeco-inline-feedback--success", ".jobs-s-apply"],
      text: ["your application was sent", "application submitted", "applied \\d+ \\w+ ago"],
    },
  };
  if (typeof module !== "undefined" && module.exports) module.exports = site;
  else root.JH_SITES = [...(root.JH_SITES || []), site];
})(globalThis);
