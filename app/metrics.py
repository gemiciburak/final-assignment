"""Prometheus metrics exposed on GET /metrics.

Naming follows Prometheus conventions: counters end in _total, durations are
measured in seconds, and labels have low cardinality (we label by the route
TEMPLATE such as /r/{code}, never by the concrete URL).
"""

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, Info, generate_latest

from app import __version__
from app.config import settings

HTTP_REQUESTS = Counter(
    "snip_http_requests_total",
    "Total HTTP requests handled",
    ["method", "route", "status"],
)

HTTP_LATENCY = Histogram(
    "snip_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "route"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
)

IN_PROGRESS = Gauge("snip_http_requests_in_progress", "Requests currently being processed")

LINKS_CREATED = Counter("snip_links_created_total", "Short links created")
REDIRECTS = Counter("snip_redirects_total", "Redirects served", ["result"])  # found / not_found
LINKS_STORED = Gauge("snip_links_stored", "Number of links currently stored")

APP_INFO = Info("snip_app", "Build and owner information")
APP_INFO.info(
    {
        "version": __version__,
        "student": settings.student_name,
        "student_id": settings.student_id,
        "env": settings.environment,
    }
)


def observe_request(method: str, route: str, status: int, seconds: float) -> None:
    HTTP_REQUESTS.labels(method, route, str(status)).inc()
    HTTP_LATENCY.labels(method, route).observe(seconds)


def render() -> tuple[bytes, str]:
    return generate_latest(), CONTENT_TYPE_LATEST
