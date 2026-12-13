"""FastAPI entry point."""

import time

from fastapi import FastAPI

from app import __version__
from app.config import settings

START_TIME = time.time()

app = FastAPI(
    title="Snip URL Shortener",
    version=__version__,
    description=f"ESOF401 final assignment - {settings.student_name}",
)


@app.get("/health", tags=["ops"])
def health() -> dict:
    """Liveness/readiness probe used by Docker, CI smoke tests and Prometheus."""
    return {
        "status": "ok",
        "service": settings.service_name,
        "version": __version__,
        "uptime_seconds": round(time.time() - START_TIME, 1),
    }
