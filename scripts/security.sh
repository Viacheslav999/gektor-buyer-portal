#!/usr/bin/env bash
set -euo pipefail
export PATH="$PWD/.venv/bin:$PATH"
tmp=$(mktemp -d)
bandit -rq services/*/app common scripts
semgrep scan --config=p/owasp-top-ten --config=p/python --metrics=off --error common services frontend/src scripts
uv export --no-dev --frozen --no-emit-project -o "$tmp/requirements.txt" >/dev/null
pip-audit --disable-pip --no-deps -r "$tmp/requirements.txt"
(cd frontend && npm audit --audit-level=high)
git archive HEAD | tar -xf - -C "$tmp"
gitleaks dir --redact "$tmp"
trivy fs --scanners vuln,misconfig --severity HIGH,CRITICAL --exit-code 1 "$tmp"
for service in orders notifications identity frontend postgres redis rabbitmq; do
  trivy image --severity HIGH,CRITICAL --exit-code 1 "${REGISTRY:-gektor}/$service:${TAG:-local}"
done
docker run --rm --network host \
  -v "$PWD/tests/security:/zap/wrk:ro" \
  ghcr.io/zaproxy/zaproxy:2.17.0 \
  zap-baseline.py -t http://127.0.0.1:8080 -m 1 -c zap-baseline.conf
