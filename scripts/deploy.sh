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
NETWORK_RECONCILER="$(git show HEAD:scripts/reconcile-network.sh)"

reconcile_network() {
    bash -c "$NETWORK_RECONCILER"
}

PREVIOUS_TAG=""
if [[ -f secrets/deployed-tag ]]; then
    PREVIOUS_TAG="$(cat secrets/deployed-tag)"
fi

rollback() {
    local rc=$?
    trap - ERR

    echo "Deployment failed (exit $rc)" >&2

    if [[ "$PREVIOUS_TAG" =~ ^[0-9a-f]{40}$ ]]; then
        echo "Rolling back to $PREVIOUS_TAG"

        if git switch --detach "$PREVIOUS_TAG" &&
           export TAG="$PREVIOUS_TAG" &&
           docker compose pull &&
           reconcile_network &&
           bash scripts/rollout.sh --wait --wait-timeout 180 &&
           bash scripts/smoke.sh "$(grep '^PUBLIC_APP_URL=' .env | cut -d= -f2- | sed 's:/$::')"; then
            echo "Rollback successful"
        else
            echo "Rollback failed. Manual recovery required." >&2
        fi
    else
        echo "No previous deployment available." >&2
    fi

    exit "$rc"
}

trap rollback ERR

docker compose pull
reconcile_network
bash scripts/rollout.sh --wait --wait-timeout 180
bash scripts/smoke.sh "$(grep '^PUBLIC_APP_URL=' .env | cut -d= -f2- | sed 's:/$::')"
printf '%s\n' "$TAG" > secrets/deployed-tag

trap - ERR
