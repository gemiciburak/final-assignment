#!/usr/bin/env bash
# End-to-end smoke test of the running stack. Used by the CI "deploy" job and
# runnable locally after `docker compose up -d`. Fails (exit 1) on the first problem.
set -euo pipefail

APP=${APP_URL:-http://localhost:8000}
PROM=${PROM_URL:-http://localhost:9090}
LOKI=${LOKI_URL:-http://localhost:3100}
JAEGER=${JAEGER_URL:-http://localhost:16686}
GRAFANA=${GRAFANA_URL:-http://localhost:3000}

wait_for() {  # wait_for <name> <url>
  for _ in $(seq 1 60); do
    if curl -fs -o /dev/null "$2"; then echo "ok   $1 is up"; return 0; fi
    sleep 2
  done
  echo "FAIL $1 did not become ready ($2)"; exit 1
}

wait_for app        "$APP/health"
wait_for prometheus "$PROM/-/ready"
wait_for loki       "$LOKI/ready"
wait_for jaeger     "$JAEGER/"
wait_for grafana    "$GRAFANA/api/health"

echo "--- generating traffic"
python3 "$(dirname "$0")/generate_traffic.py" --base-url "$APP" --seconds "${TRAFFIC_SECONDS:-20}" --rps 10
sleep 15   # let Prometheus scrape, Alloy ship logs and the span batch flush

check() {  # check <description> <command producing a number> -> must be > 0
  local n; n=$(eval "$2" || echo 0)
  if [ "${n:-0}" -gt 0 ] 2>/dev/null; then echo "ok   $1 ($n)"; else echo "FAIL $1"; exit 1; fi
}

check "Prometheus target 'snip' is up" \
  "curl -fsS '$PROM/api/v1/query' --data-urlencode 'query=up{job=\"snip\"}' | python3 -c 'import sys,json; r=json.load(sys.stdin)[\"data\"][\"result\"]; print(int(r[0][\"value\"][1]) if r else 0)'"
check "Prometheus has request metrics" \
  "curl -fsS '$PROM/api/v1/query' --data-urlencode 'query=sum(snip_http_requests_total)' | python3 -c 'import sys,json; r=json.load(sys.stdin)[\"data\"][\"result\"]; print(int(float(r[0][\"value\"][1])) if r else 0)'"
check "Loki has error logs from the app" \
  "curl -fsSG '$LOKI/loki/api/v1/query_range' --data-urlencode 'query={service=\"snip\", level=\"error\"}' --data-urlencode 'since=10m' | python3 -c 'import sys,json; print(sum(len(s[\"values\"]) for s in json.load(sys.stdin)[\"data\"][\"result\"]))'"
check "Jaeger has traces for service 'snip'" \
  "curl -fsS '$JAEGER/api/traces?service=snip&limit=20&lookback=1h' | python3 -c 'import sys,json; print(len(json.load(sys.stdin)[\"data\"]))'"

echo "All smoke checks passed."
