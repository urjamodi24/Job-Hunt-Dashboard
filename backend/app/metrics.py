# Prometheus metrics. /metrics also has per-route request counts and latency histograms
# from prometheus-fastapi-instrumentator; these are the app-specific ones.
from prometheus_client import Counter, Histogram

# result: created | existing | replayed | key_reused | conflict
EXTENSION_SAVES = Counter(
    "extension_saves_total", "Saves received from the Chrome extension", ["result"]
)

# The 4 dashboard queries together, per range. Buckets in seconds, around our measured
# local query times (docs/perf/dashboard-explain.md).
DASHBOARD_QUERY_SECONDS = Histogram(
    "dashboard_query_seconds",
    "Time to run the dashboard's database queries",
    ["range"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5),
)
