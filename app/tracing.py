"""OpenTelemetry tracing.

The FastAPI instrumentation creates one "server" span per HTTP request; our own
code adds child spans (e.g. the SQLite queries). Spans are batched and exported
over OTLP/HTTP to Jaeger, which listens on port 4318.

Tracing is switched on only when OTEL_EXPORTER_OTLP_ENDPOINT is set, so unit
tests and plain local runs do not try to reach a collector.
"""

import logging
import os

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from app import __version__
from app.config import Settings

log = logging.getLogger("snip.tracing")


def setup_tracing(app, cfg: Settings) -> None:
    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
    if not endpoint:
        log.info("tracing disabled (OTEL_EXPORTER_OTLP_ENDPOINT not set)")
        return

    # Resource attributes describe WHO produced the spans; Jaeger shows them per trace.
    resource = Resource.create(
        {
            "service.name": cfg.service_name,
            "service.version": __version__,
            "deployment.environment": cfg.environment,
            "student.name": cfg.student_name,
            "student.id": cfg.student_id,
        }
    )
    provider = TracerProvider(resource=resource)
    # The exporter reads the endpoint from the env var and appends /v1/traces.
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(provider)

    # Don't trace the probe/scrape endpoints - they would drown the real traffic.
    FastAPIInstrumentor.instrument_app(app, excluded_urls="health,metrics")
    log.info("tracing enabled", extra={"otlp_endpoint": endpoint})


def current_trace_ids() -> tuple[str | None, str | None]:
    """trace_id/span_id of the active span, formatted like Jaeger shows them."""
    ctx = trace.get_current_span().get_span_context()
    if not ctx.is_valid:
        return None, None
    return format(ctx.trace_id, "032x"), format(ctx.span_id, "016x")
