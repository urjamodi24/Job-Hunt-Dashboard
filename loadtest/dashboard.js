// k6: 50 virtual users open the dashboard for 2 minutes.
// Run: see loadtest/README.md. BASE, EMAIL and PASSWORD come from -e flags.
import http from "k6/http";
import { check, sleep } from "k6";

const BASE = __ENV.BASE || "http://localhost:8000";

export const options = {
  vus: 50,
  duration: "2m",
  thresholds: {
    http_req_failed: ["rate<0.01"], // under 1% errors
    http_req_duration: ["p(95)<500"], // 95% of requests under 500 ms
  },
};

// Runs once: log in as the seeded user (10k applications) and share the token.
export function setup() {
  const res = http.post(
    `${BASE}/api/v1/auth/login`,
    JSON.stringify({ email: __ENV.EMAIL, password: __ENV.PASSWORD }),
    { headers: { "Content-Type": "application/json" } },
  );
  check(res, { "login ok": (r) => r.status === 200 });
  return { token: res.json("access_token") };
}

export default function (data) {
  const res = http.get(`${BASE}/api/v1/dashboard?range=30d`, {
    headers: { Authorization: `Bearer ${data.token}` },
    tags: { name: "GET /dashboard" },
  });
  check(res, { "status 200": (r) => r.status === 200 });
  sleep(1); // think time: a person doesn't reload the dashboard non-stop
}
