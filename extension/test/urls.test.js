// Same cases as backend/tests/test_job_urls.py: both copies of the rules must agree.
const test = require("node:test");
const assert = require("node:assert/strict");
const { normalise, platformFor } = require("../lib/urls.js");

const CASES = [
  ["https://www.linkedin.com/jobs/view/4012345678/?trackingId=abc%3D%3D&refId=x", "https://www.linkedin.com/jobs/view/4012345678/", "4012345678"],
  ["https://in.linkedin.com/jobs/view/backend-engineer-at-acme-4012345678?position=1", "https://www.linkedin.com/jobs/view/4012345678/", "4012345678"],
  ["https://www.linkedin.com/jobs/collections/recommended/?currentJobId=4012345678", "https://www.linkedin.com/jobs/view/4012345678/", "4012345678"],
  [
    "https://www.naukri.com/job-listings-backend-developer-acme-bengaluru-3-to-5-years-101224500123?src=jobsearchDesk&sid=1",
    "https://www.naukri.com/job-listings-backend-developer-acme-bengaluru-3-to-5-years-101224500123",
    "101224500123",
  ],
  ["https://Careers.Example.com/jobs/42?utm_source=x&team=platform#apply", "https://careers.example.com/jobs/42?team=platform", null],
];

for (const [raw, url, jobId] of CASES) {
  test(`normalise ${raw.slice(0, 50)}`, () => {
    assert.deepEqual(normalise(raw), { url, jobId });
  });
}

test("rejects non-web URLs", () => {
  assert.throws(() => normalise("javascript:alert(1)"));
});

test("platformFor", () => {
  assert.equal(platformFor("https://in.linkedin.com/jobs/view/1"), "linkedin");
  assert.equal(platformFor("https://www.naukri.com/x"), "naukri");
  assert.equal(platformFor("https://notlinkedin.com/x"), "other");
});
