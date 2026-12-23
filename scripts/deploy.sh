#!/usr/bin/env bash
set -euo pipefail
[[ "$1" =~ ^[0-9a-f]{40}$ ]]
git fetch origin main
test "$(git rev-parse origin/main)" = "$1"
git diff --exit-code --quiet
if docker compose ps --status running --services | grep -qx postgres; then
  bash scripts/backup.sh
fi
git switch --detach "$1"
export COMPOSE_PARALLEL_LIMIT=1
export TAG="$1"
export COMPOSE_FILE=compose.yaml:compose.production.yaml
grep -Eq '^PUBLIC_APP_URL=https://[^/]+/?$' .env
grep -Eq '^REGISTRY=ghcr.io/' .env
docker compose config -q
docker compose pull
bash scripts/rollout.sh --wait --wait-timeout 180
bash scripts/smoke.sh "$(grep '^PUBLIC_APP_URL=' .env | cut -d= -f2- | sed 's:/$::')"
printf '%s\n' "$TAG" > secrets/deployed-tag
