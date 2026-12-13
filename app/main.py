"""FastAPI entry point: routes for the Snip URL shortener."""

import logging
import time

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, HttpUrl

from app import __version__
from app.config import Settings, settings
from app.logging_config import setup_logging
from app.storage import LinkStore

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
    async def access_log(request: Request, call_next):
        """One structured log line per request; level depends on the status code."""
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            log.exception(
                "unhandled error while processing request",
                extra={"method": request.method, "path": request.url.path, "status": 500},
            )
            response = JSONResponse({"detail": "internal server error"}, status_code=500)
        duration_ms = round((time.perf_counter() - start) * 1000, 2)
        status = response.status_code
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

    @app.post("/api/links", status_code=201, response_model=LinkOut, tags=["links"])
    def create_link(payload: LinkIn) -> LinkOut:
        """Shorten a URL."""
        link = app.state.store.create(str(payload.url))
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
        link = app.state.store.hit(code)
        if link is None:
            log.warning("redirect requested for unknown code", extra={"code": code})
            raise HTTPException(status_code=404, detail=f"short code '{code}' not found")
        log.info("redirecting", extra={"code": code, "target": link.url, "hits": link.hits})
        return RedirectResponse(link.url, status_code=307)

    return app


app = create_app()
