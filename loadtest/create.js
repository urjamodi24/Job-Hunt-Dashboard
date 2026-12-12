// k6: 50 virtual users, each its own account, add applications for 2 minutes.
// Each user stays under the API's limit of 60 saves/minute (1 save + 1 s think time),
// so this measures the normal path. 429s would show up as failed checks.
import http from "k6/http";
import { check, sleep } from "k6";

const BASE = __ENV.BASE || "http://localhost:8000";
const VUS = 50;

export const options = {
  vus: VUS,
  duration: "2m",
  thresholds: {
    http_req_failed: ["rate<0.01"],
    "http_req_duration{name:POST /applications}": ["p(95)<500"],
  },
};

// Runs once: register one throwaway user per virtual user.
export function setup() {
  const run = Date.now();
  const tokens = [];
  for (let i = 0; i < VUS; i++) {
    const res = http.post(
      `${BASE}/api/v1/auth/register`,
      JSON.stringify({ email: `k6-${run}-${i}@example.test`, password: "k6-load-test-pass" }),
      { headers: { "Content-Type": "application/json" }, tags: { name: "setup register" } },
    );
    tokens.push(res.json("access_token"));
  }
  return { tokens };
}

export default function (data) {
  const res = http.post(
    `${BASE}/api/v1/applications`,
    JSON.stringify({ company: `K6 Co ${__ITER}`, role: "Load Tester", status: "applied" }),
    {
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${data.tokens[__VU - 1]}` },
      tags: { name: "POST /applications" },
    },
  );
  check(res, { "status 201": (r) => r.status === 201, "not rate limited": (r) => r.status !== 429 });
  sleep(1);
}
