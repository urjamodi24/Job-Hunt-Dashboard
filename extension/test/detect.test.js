// Selector configs against hand-written fixture pages that mimic each site's structure.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { JSDOM } = require("jsdom");
const { siteFor, readJob, appliedConfirmed } = require("../lib/detect.js");
const SITES = [require("../sites/linkedin.js"), require("../sites/naukri.js")];

const page = (name) =>
  new JSDOM(fs.readFileSync(path.join(__dirname, "fixtures", name), "utf8")).window.document;
const LI = "https://www.linkedin.com/jobs/view/4012345678/?trackingId=x";
const NK = "https://www.naukri.com/job-listings-backend-developer-acme-pune-2-to-4-years-101224500123?src=x";

test("siteFor matches by host", () => {
  assert.equal(siteFor(LI, SITES).platform, "linkedin");
  assert.equal(siteFor("https://in.linkedin.com/jobs/view/1", SITES).platform, "linkedin");
  assert.equal(siteFor(NK, SITES).platform, "naukri");
  assert.equal(siteFor("https://example.com/jobs/1", SITES), null);
});

test("LinkedIn signed-in job page", () => {
  assert.deepEqual(readJob(page("linkedin-job.html"), LI, siteFor(LI, SITES)), {
    company: "Acme Technologies",
    role: "Backend Engineer (Python)",
    job_url: "https://www.linkedin.com/jobs/view/4012345678/",
    job_id: "4012345678",
  });
});

test("LinkedIn public job page uses the fallback selectors", () => {
  const job = readJob(page("linkedin-public.html"), LI, siteFor(LI, SITES));
  assert.equal(job.company, "Globex");
  assert.equal(job.role, "Software Engineer II");
});

test("LinkedIn feed is not a job page", () => {
  const feed = "https://www.linkedin.com/feed/";
  assert.equal(readJob(page("linkedin-feed.html"), feed, siteFor(feed, SITES)), null);
});

test("job URL but no job details yet (page still loading) -> null", () => {
  assert.equal(readJob(page("linkedin-feed.html"), LI, siteFor(LI, SITES)), null);
});

test("LinkedIn Easy Apply confirmation", () => {
  const site = siteFor(LI, SITES);
  assert.equal(appliedConfirmed(page("linkedin-job.html"), site), false);
  assert.equal(appliedConfirmed(page("linkedin-applied.html"), site), true);
});

test("Naukri job page and applied state", () => {
  const site = siteFor(NK, SITES);
  const job = readJob(page("naukri-job.html"), NK, site);
  assert.equal(job.company, "Acme Pvt Ltd");
  assert.equal(job.role, "Backend Developer");
  assert.equal(job.job_id, "101224500123");
  assert.equal(appliedConfirmed(page("naukri-job.html"), site), false);
  assert.equal(appliedConfirmed(page("naukri-applied.html"), site), true);
});
