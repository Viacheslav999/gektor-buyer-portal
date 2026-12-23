#!/usr/bin/env bash
set -euo pipefail
export PATH="$PWD/.venv/bin:$PWD/frontend/node_modules/.bin:$PATH"
: "${TEST_MAILBOX:?use scripts/check.sh for isolated tests}"
[[ "${ENVIRONMENT:-}" == test && -z "${RESEND_API_KEY:-}" ]]
mkdir -p "$TEST_MAILBOX"
for svc in orders identity notifications; do python -m common.migrate "$svc"; done
python -m services.orders.app.seed
python -m services.orders.app.seed
pids=()
stop() { for pid in "${pids[@]}"; do if kill -0 "$pid" 2>/dev/null; then kill "$pid"; fi; done; }
trap stop EXIT
python -m uvicorn services.identity.app.main:app --no-access-log --port 8111 & pids+=($!)
REDIS_URL="redis://orders:$REDIS_ORDERS_PASSWORD@127.0.0.1:45389" python -m uvicorn services.orders.app.main:app --no-access-log --port 8112 & pids+=($!)
python -m tests.integration.mailbox & pids+=($!)
(cd frontend && exec vite preview --host 127.0.0.1) & pids+=($!)
for port in 8111 8112 8113; do
  curl -fsS --retry 20 --retry-delay 1 --retry-all-errors "http://127.0.0.1:$port/health/ready"
done
for pid in "${pids[@]}"; do kill -0 "$pid"; done
pytest -q services tests/integration --cov=services.orders.app.domain --cov=services.identity.app.domain --cov-report=term-missing --cov-fail-under=90
(cd frontend && npm run e2e)
