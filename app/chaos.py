"""Controlled fault injection so the observability tools have something to show.

When CHAOS_ENABLED=true:
  * a small share of requests (CHAOS_SLOW_RATE) take 0.8-1.5 s -> slow traces, p95 alert
  * a small share of requests (CHAOS_ERROR_RATE) fail with 500 -> error logs, 5xx metrics
  * a client can force either case with the header  X-Simulate: slow  |  X-Simulate: error
"""

import logging
import random
import time

from opentelemetry import trace

from app.config import Settings

log = logging.getLogger("snip.chaos")
tracer = trace.get_tracer("snip.chaos")


class SimulatedFailure(RuntimeError):
    """Raised on purpose to produce a 500 response."""


def validate_target(url: str, cfg: Settings, forced: str | None) -> None:
    """Pretend to check that the target URL is reachable (normally 5-30 ms)."""
    with tracer.start_as_current_span("validate target url") as span:
        span.set_attribute("url.full", url)
        delay = random.uniform(0.005, 0.03)
        slow = cfg.chaos_enabled and (forced == "slow" or random.random() < cfg.slow_rate)
        if slow:
            delay = random.uniform(0.8, 1.5)
            span.set_attribute("snip.simulated_slow", True)
            log.warning(
                "target validation is slow", extra={"target": url, "delay_ms": int(delay * 1000)}
            )
        time.sleep(delay)


def maybe_fail(operation: str, cfg: Settings, forced: str | None) -> None:
    if cfg.chaos_enabled and (forced == "error" or random.random() < cfg.error_rate):
        raise SimulatedFailure(f"simulated database failure during {operation}")
