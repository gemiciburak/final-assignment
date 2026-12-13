#!/usr/bin/env python3
"""Generate realistic traffic against Snip (standard library only).

Mix: create links, follow them, read stats, hit unknown codes (404),
send invalid URLs (422) and force a few slow requests / server errors
with the X-Simulate header.

Usage:  python3 scripts/generate_traffic.py [--base-url URL] [--seconds 120] [--rps 5]
"""

import argparse
import json
import random
import time
import urllib.error
import urllib.request
from collections import Counter


def call(base, method, path, body=None, headers=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base + path, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    for k, v in (headers or {}).items():
        req.add_header(k, v)

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **kw):
            return None

    opener = urllib.request.build_opener(NoRedirect)
    try:
        with opener.open(req, timeout=10) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        return e.code, None
    except urllib.error.URLError as e:
        print(f"connection failed: {e.reason}")
        return 0, None


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--base-url", default="http://localhost:8000")
    p.add_argument("--seconds", type=int, default=120)
    p.add_argument("--rps", type=float, default=5)
    args = p.parse_args()

    codes, stats = [], Counter()
    sites = [
        "https://www.nisantasi.edu.tr",
        "https://grafana.com/docs",
        "https://prometheus.io",
        "https://opentelemetry.io",
        "https://docs.docker.com",
        "https://github.com/features/actions",
    ]
    end = time.time() + args.seconds
    print(f"Sending ~{args.rps} req/s to {args.base_url} for {args.seconds}s ...")
    while time.time() < end:
        roll = random.random()
        if roll < 0.25 or not codes:
            status, body = call(
                args.base_url,
                "POST",
                "/api/links",
                {"url": f"{random.choice(sites)}/?ref={random.randint(1, 9999)}"},
            )
            if status == 201:
                codes.append(body["code"])
        elif roll < 0.65:
            status, _ = call(args.base_url, "GET", f"/r/{random.choice(codes)}")
        elif roll < 0.80:
            status, _ = call(args.base_url, "GET", f"/api/links/{random.choice(codes)}")
        elif roll < 0.88:
            status, _ = call(args.base_url, "GET", "/api/links?limit=10")
        elif roll < 0.94:
            status, _ = call(args.base_url, "GET", f"/r/missing{random.randint(1, 999)}")  # 404
        elif roll < 0.97:
            status, _ = call(args.base_url, "POST", "/api/links", {"url": "not a url"})  # 422
        elif roll < 0.985:
            status, _ = call(
                args.base_url,
                "POST",
                "/api/links",
                {"url": "https://slow.example"},
                {"X-Simulate": "slow"},
            )  # slow
        else:
            status, _ = call(
                args.base_url, "GET", f"/r/{random.choice(codes)}", headers={"X-Simulate": "error"}
            )  # 500
        stats[status] += 1
        time.sleep(random.expovariate(args.rps))

    print("Done. Responses by status:", dict(sorted(stats.items())))


if __name__ == "__main__":
    main()
