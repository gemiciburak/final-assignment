"""API tests - run locally with `pytest` and in the GitHub Actions `test` job."""


def test_health_reports_ok(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["database"] == "up"


def test_create_link_returns_short_url(client):
    r = client.post("/api/links", json={"url": "https://www.nisantasi.edu.tr"})
    assert r.status_code == 201
    body = r.json()
    assert len(body["code"]) == 6
    assert body["short_url"] == f"http://test/r/{body['code']}"
    assert body["hits"] == 0


def test_invalid_url_is_rejected(client):
    r = client.post("/api/links", json={"url": "not-a-url"})
    assert r.status_code == 422


def test_redirect_and_hit_counter(client):
    code = client.post("/api/links", json={"url": "https://example.com/"}).json()["code"]

    r = client.get(f"/r/{code}", follow_redirects=False)
    assert r.status_code == 307
    assert r.headers["location"] == "https://example.com/"

    client.get(f"/r/{code}", follow_redirects=False)
    assert client.get(f"/api/links/{code}").json()["hits"] == 2


def test_unknown_code_returns_404(client):
    assert client.get("/r/doesnotexist", follow_redirects=False).status_code == 404
    assert client.get("/api/links/doesnotexist").status_code == 404


def test_list_links_newest_first(client):
    for i in range(3):
        client.post("/api/links", json={"url": f"https://example.com/{i}"})
    links = client.get("/api/links?limit=2").json()
    assert len(links) == 2


def test_metrics_endpoint_exposes_request_counters(client):
    client.post("/api/links", json={"url": "https://example.com/"})
    client.get("/r/nope", follow_redirects=False)
    body = client.get("/metrics").text
    assert "snip_http_requests_total" in body
    assert 'route="/r/{code}"' in body
    assert "snip_http_request_duration_seconds_bucket" in body
    assert "snip_links_created_total" in body
