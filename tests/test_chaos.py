"""Fault injection must be off by default and work when enabled."""

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.storage import LinkStore


def test_simulate_header_is_ignored_when_chaos_disabled(client):
    r = client.post(
        "/api/links", json={"url": "https://example.com/"}, headers={"X-Simulate": "error"}
    )
    assert r.status_code == 201


def test_forced_error_returns_500_when_chaos_enabled():
    cfg = Settings(db_path=":memory:", chaos_enabled=True, slow_rate=0.0, error_rate=0.0)
    with TestClient(create_app(cfg, store=LinkStore(":memory:"))) as c:
        r = c.post(
            "/api/links", json={"url": "https://example.com/"}, headers={"X-Simulate": "error"}
        )
        assert r.status_code == 500
        assert r.json() == {"detail": "internal server error"}
        # the failure is counted as a 5xx in the metrics
        assert 'status="500"' in c.get("/metrics").text
