#!/usr/bin/env bash
set -euo pipefail

NETWORK=gektor_external

if ! docker network inspect "$NETWORK" >/dev/null 2>&1; then
    exit 0
fi

if git show HEAD:compose.yaml | grep -q 'subnet: 172.29.86.0/24'; then
    EXPECTED=172.29.86.0/24
else
    EXPECTED=legacy
fi

CURRENT="$(docker network inspect "$NETWORK" \
    --format '{{range .IPAM.Config}}{{.Subnet}}{{end}}')"

if [[ "$CURRENT" == "$EXPECTED" ]]; then
    exit 0
fi

if [[ "$EXPECTED" == legacy && "$CURRENT" != 172.29.86.0/24 ]]; then
    exit 0
fi

CONTAINERS="$(docker network inspect "$NETWORK" \
    --format '{{range .Containers}}{{println .Name}}{{end}}')"

if [[ -n "$CONTAINERS" && "$CONTAINERS" != gektor-frontend-1 ]]; then
    echo "Unexpected containers on $NETWORK; aborting" >&2
    exit 1
fi

echo "Recreating Gektor external network: $CURRENT -> $EXPECTED"

docker compose stop frontend
docker compose rm -f frontend
docker network rm "$NETWORK"
