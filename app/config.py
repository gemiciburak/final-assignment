"""Application settings, read from environment variables (12-factor style).

Nothing secret lives here: every value has a safe default for local runs and
can be overridden from docker-compose.yml, the CI pipeline or a local .env.
"""

import os
from dataclasses import dataclass, field


def _float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    service_name: str = field(default_factory=lambda: os.getenv("SERVICE_NAME", "snip"))
    environment: str = field(default_factory=lambda: os.getenv("APP_ENV", "local"))
    student_name: str = field(default_factory=lambda: os.getenv("STUDENT_NAME", "Burak Gemici"))
    student_id: str = field(default_factory=lambda: os.getenv("STUDENT_ID", "unset"))
    log_level: str = field(default_factory=lambda: os.getenv("LOG_LEVEL", "INFO").upper())
    db_path: str = field(default_factory=lambda: os.getenv("DB_PATH", "data/snip.db"))
    base_url: str = field(default_factory=lambda: os.getenv("BASE_URL", "http://localhost:8000"))
    # Fault injection for the demo (off by default, so tests are deterministic):
    # CHAOS_ENABLED also allows forcing a fault with the "X-Simulate: slow|error" header.
    chaos_enabled: bool = field(
        default_factory=lambda: os.getenv("CHAOS_ENABLED", "false").lower() == "true"
    )
    slow_rate: float = field(default_factory=lambda: _float("CHAOS_SLOW_RATE", 0.0))
    error_rate: float = field(default_factory=lambda: _float("CHAOS_ERROR_RATE", 0.0))


settings = Settings()
