#!/usr/bin/env bash
set -euo pipefail
# Compose 2.29.7 crashes during concurrent recreation of shared dependencies.
if [[ "$(docker compose version --short)" == 2.29.7* ]]; then
  docker compose down
fi
docker compose up --no-build -d "$@"
