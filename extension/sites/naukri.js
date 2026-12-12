// Naukri selectors. Naukri's class names carry build hashes (styles_jd-header-title__rZwM1),
// so we match the stable part with [class*="..."]. Each list is tried in order.
(function (root) {
  const site = {
    platform: "naukri",
    hostSuffix: "naukri.com",
    title: ["[class*='jd-header-title']", "h1.jd-header-title", "h1"],
    company: ["[class*='jd-header-comp-name'] a", "[class*='jd-header-comp-name']"],
    applied: {
      selectors: ["#already-applied", "[class*='already-applied']"],
      containers: ["[class*='apply-message']", "[class*='apply-status']", "[class*='apply-button-container']"],
      text: ["successfully applied", "applied to", "^applied$"],
    },
  };
  if (typeof module !== "undefined" && module.exports) module.exports = site;
  else root.JH_SITES = [...(root.JH_SITES || []), site];
})(globalThis);
