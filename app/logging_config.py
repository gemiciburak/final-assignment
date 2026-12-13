"""Structured JSON logging.

Every log record becomes ONE line of JSON on stdout. Docker captures stdout,
Grafana Alloy ships it to Loki, and Loki can then filter on any field
(level, route, status, trace_id...). No third-party logging library needed.
"""

import json
import logging
import sys
from datetime import UTC, datetime

from app.config import settings
from app.tracing import current_trace_ids

# Attributes that every LogRecord has; anything else was passed via `extra=`.
_RESERVED = set(logging.makeLogRecord({}).__dict__) | {"message", "asctime", "color_message"}


def _student() -> str:
    """Owner tag on every log line (assignment evidence): "Name (ID)"."""
    if settings.student_id in ("", "unset"):
        return settings.student_name
    return f"{settings.student_name} ({settings.student_id})"


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(
                timespec="milliseconds"
            ),
            "level": record.levelname.lower(),
            "logger": record.name,
            "message": record.getMessage(),
            "service": settings.service_name,
            "env": settings.environment,
            "student": _student(),
        }
        # Correlate logs with traces: Grafana turns trace_id into a link to Jaeger.
        trace_id, span_id = current_trace_ids()
        if trace_id:
            payload["trace_id"] = trace_id
            payload["span_id"] = span_id
        # Fields passed with logger.info("...", extra={...})
        for key, value in record.__dict__.items():
            if key not in _RESERVED and not key.startswith("_"):
                payload[key] = value
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def setup_logging() -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(settings.log_level)
    # Uvicorn's own access log would duplicate our request log line.
    logging.getLogger("uvicorn.access").disabled = True
    logging.getLogger("httpx").setLevel(logging.WARNING)
    for name in ("uvicorn", "uvicorn.error"):
        logging.getLogger(name).handlers[:] = []
        logging.getLogger(name).propagate = True
