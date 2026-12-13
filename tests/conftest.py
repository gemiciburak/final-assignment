import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.storage import LinkStore


@pytest.fixture()
def client():
    """A fresh app with an in-memory database for every test."""
    cfg = Settings(db_path=":memory:", base_url="http://test")
    app = create_app(cfg, store=LinkStore(":memory:"))
    with TestClient(app) as c:
        yield c
