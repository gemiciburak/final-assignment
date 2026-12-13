# syntax=docker/dockerfile:1
# ---------------------------------------------------------------------------
# Stage 1 - "builder": install Python dependencies into an isolated venv.
# Build tools and pip caches stay in this stage and never reach the final image.
# ---------------------------------------------------------------------------
FROM python:3.12-slim AS builder

ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Copy only the requirements first so this layer is cached until they change.
COPY requirements.txt .
RUN pip install -r requirements.txt

# ---------------------------------------------------------------------------
# Stage 2 - "runtime": small image with just the venv and the app code.
# ---------------------------------------------------------------------------
FROM python:3.12-slim AS runtime

LABEL org.opencontainers.image.title="snip" \
      org.opencontainers.image.description="Observable URL shortener - ESOF401 final assignment" \
      org.opencontainers.image.authors="Burak Gemici" \
      org.opencontainers.image.source="https://github.com/gemiciburak/final-assignment"

ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DB_PATH=/data/snip.db

# Run as an unprivileged user, never as root.
RUN useradd --create-home --uid 10001 snip && mkdir /data && chown snip:snip /data

COPY --from=builder /opt/venv /opt/venv
WORKDIR /srv
COPY --chown=snip:snip app ./app

USER snip
EXPOSE 8000
VOLUME ["/data"]

# Docker marks the container "unhealthy" if /health stops answering.
HEALTHCHECK --interval=15s --timeout=3s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2).status == 200 else 1)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
