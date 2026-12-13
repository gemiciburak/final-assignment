"""FastAPI entry point: routes for the Snip URL shortener."""

import logging
import time

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from opentelemetry import trace
from pydantic import BaseModel, HttpUrl

from app import __version__, chaos, metrics
from app.config import Settings, settings
from app.logging_config import setup_logging
from app.storage import LinkStore
from app.tracing import setup_tracing

setup_logging()
log = logging.getLogger("snip")


class LinkIn(BaseModel):
    url: HttpUrl


class LinkOut(BaseModel):
    code: str
    url: str
    short_url: str
    created_at: str
    hits: int


def create_app(cfg: Settings = settings, store: LinkStore | None = None) -> FastAPI:
    app = FastAPI(
        title="Snip URL Shortener",
        version=__version__,
        description=f"ESOF401 final assignment - {cfg.student_name}",
    )
    app.state.store = store or LinkStore(cfg.db_path)
    app.state.started = time.time()

    log.info(
        "application starting",
        extra={"version": __version__, "student_id": cfg.student_id, "db_path": cfg.db_path},
    )

    @app.middleware("http")
    async def observe(request: Request, call_next):
        """Per-request access log + Prometheus metrics; log level depends on status."""
        start = time.perf_counter()
        metrics.IN_PROGRESS.inc()
        try:
            response = await call_next(request)
        except Exception as exc:
            trace.get_current_span().record_exception(exc)
            log.exception(
                "unhandled error while processing request",
                extra={"method": request.method, "path": request.url.path, "status": 500},
            )
            response = JSONResponse({"detail": "internal server error"}, status_code=500)
        finally:
            metrics.IN_PROGRESS.dec()
        elapsed = time.perf_counter() - start
        duration_ms = round(elapsed * 1000, 2)
        status = response.status_code
        # Label by route template (/r/{code}) to keep metric cardinality low.
        route = getattr(request.scope.get("route"), "path", "unmatched")
        if route != "/metrics":
            metrics.observe_request(request.method, route, status, elapsed)
        level = (
            logging.ERROR if status >= 500 else logging.WARNING if status >= 400 else logging.INFO
        )
        if request.url.path not in ("/metrics", "/health") or status >= 400:
            log.log(
                level,
                f"{request.method} {request.url.path} -> {status}",
                extra={
                    "method": request.method,
                    "path": request.url.path,
                    "route": route,
                    "status": status,
                    "duration_ms": duration_ms,
                    "client": request.client.host if request.client else None,
                },
            )
        return response

    def to_out(link) -> LinkOut:
        return LinkOut(short_url=f"{cfg.base_url}/r/{link.code}", **link.__dict__)

    @app.get("/health", tags=["ops"])
    def health() -> JSONResponse:
        """Liveness/readiness probe used by Docker, CI smoke tests and Prometheus."""
        db_ok = app.state.store.ping()
        if not db_ok:
            log.error("health check failed: database unreachable")
        body = {
            "status": "ok" if db_ok else "degraded",
            "service": cfg.service_name,
            "version": __version__,
            "database": "up" if db_ok else "down",
            "uptime_seconds": round(time.time() - app.state.started, 1),
        }
        return JSONResponse(body, status_code=200 if db_ok else 503)

    @app.get("/metrics", tags=["ops"], include_in_schema=False)
    def prometheus_metrics() -> Response:
        """Scraped by Prometheus every few seconds."""
        metrics.LINKS_STORED.set(app.state.store.count())
        body, content_type = metrics.render()
        return Response(body, media_type=content_type)

    @app.post("/api/links", status_code=201, response_model=LinkOut, tags=["links"])
    def create_link(payload: LinkIn, request: Request) -> LinkOut:
        """Shorten a URL."""
        forced = request.headers.get("x-simulate")
        chaos.validate_target(str(payload.url), cfg, forced)
        chaos.maybe_fail("insert", cfg, forced)
        link = app.state.store.create(str(payload.url))
        metrics.LINKS_CREATED.inc()
        log.info("short link created", extra={"code": link.code, "target": link.url})
        return to_out(link)

    @app.get("/api/links", response_model=list[LinkOut], tags=["links"])
    def list_links(limit: int = 20) -> list[LinkOut]:
        """List the most recently created links."""
        return [to_out(link) for link in app.state.store.list(min(max(limit, 1), 100))]

    @app.get("/api/links/{code}", response_model=LinkOut, tags=["links"])
    def link_stats(code: str) -> LinkOut:
        """Show one link and how many times it was followed."""
        link = app.state.store.get(code)
        if link is None:
            log.warning("stats requested for unknown code", extra={"code": code})
            raise HTTPException(status_code=404, detail=f"short code '{code}' not found")
        return to_out(link)

    @app.get("/r/{code}", tags=["links"])
    def follow(code: str, request: Request) -> RedirectResponse:
        """Redirect to the original URL."""
        chaos.maybe_fail("lookup", cfg, request.headers.get("x-simulate"))
        link = app.state.store.hit(code)
        if link is None:
            metrics.REDIRECTS.labels("not_found").inc()
            log.warning("redirect requested for unknown code", extra={"code": code})
            raise HTTPException(status_code=404, detail=f"short code '{code}' not found")
        metrics.REDIRECTS.labels("found").inc()
        log.info("redirecting", extra={"code": code, "target": link.url, "hits": link.hits})
        return RedirectResponse(link.url, status_code=307)

    # Added last so the OpenTelemetry middleware wraps everything above:
    # our access-log line is then written inside the request span (has trace_id).
    setup_tracing(app, cfg)
    return app


app = create_app()
