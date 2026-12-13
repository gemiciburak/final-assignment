"""Tiny SQLite-backed repository for short links.

SQLite keeps the project dependency-free (it ships with Python) while still
giving us a real I/O step that shows up as its own span in traces.
"""

import secrets
import sqlite3
import string
import threading
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from opentelemetry import trace

ALPHABET = string.ascii_letters + string.digits
tracer = trace.get_tracer("snip.storage")


def _db_span(operation: str):
    """Child span for one SQLite call - shows DB time inside the request trace."""
    return tracer.start_as_current_span(
        f"sqlite {operation} links",
        kind=trace.SpanKind.CLIENT,
        attributes={"db.system": "sqlite", "db.operation": operation, "db.sql.table": "links"},
    )


@dataclass
class Link:
    code: str
    url: str
    created_at: str
    hits: int = 0


class LinkStore:
    """Thread-safe store. One connection guarded by a lock is enough for a demo."""

    def __init__(self, db_path: str) -> None:
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._conn.execute(
                """CREATE TABLE IF NOT EXISTS links (
                       code TEXT PRIMARY KEY,
                       url TEXT NOT NULL,
                       created_at TEXT NOT NULL,
                       hits INTEGER NOT NULL DEFAULT 0
                   )"""
            )
            self._conn.commit()

    @staticmethod
    def _new_code(length: int = 6) -> str:
        return "".join(secrets.choice(ALPHABET) for _ in range(length))

    def create(self, url: str) -> Link:
        created = datetime.now(UTC).isoformat(timespec="seconds")
        with _db_span("INSERT"), self._lock:
            while True:
                code = self._new_code()
                try:
                    self._conn.execute(
                        "INSERT INTO links (code, url, created_at) VALUES (?, ?, ?)",
                        (code, url, created),
                    )
                    self._conn.commit()
                    return Link(code=code, url=url, created_at=created)
                except sqlite3.IntegrityError:  # extremely rare code collision
                    continue

    def get(self, code: str) -> Link | None:
        with _db_span("SELECT"), self._lock:
            row = self._conn.execute("SELECT * FROM links WHERE code = ?", (code,)).fetchone()
        return Link(**dict(row)) if row else None

    def hit(self, code: str) -> Link | None:
        """Increment the hit counter and return the link (None if unknown)."""
        with _db_span("UPDATE"), self._lock:
            cur = self._conn.execute("UPDATE links SET hits = hits + 1 WHERE code = ?", (code,))
            self._conn.commit()
            if cur.rowcount == 0:
                return None
            row = self._conn.execute("SELECT * FROM links WHERE code = ?", (code,)).fetchone()
        return Link(**dict(row))

    def list(self, limit: int = 50) -> list[Link]:
        with _db_span("SELECT"), self._lock:
            rows = self._conn.execute(
                "SELECT * FROM links ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [Link(**dict(r)) for r in rows]

    def count(self) -> int:
        with self._lock:
            return self._conn.execute("SELECT COUNT(*) FROM links").fetchone()[0]

    def ping(self) -> bool:
        try:
            with self._lock:
                self._conn.execute("SELECT 1")
            return True
        except sqlite3.Error:
            return False
