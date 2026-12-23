#!/usr/bin/env bash
set -euo pipefail
umask 077
dir="${BACKUP_ROOT:-backups}/$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$dir"
for db in identity orders notifications; do
  docker compose exec -T postgres pg_dump -U postgres -Fc --no-owner "$db" > "$dir/$db.dump"
  docker compose exec -T postgres pg_restore --list < "$dir/$db.dump" >/dev/null
done
(cd "$dir" && shasum -a 256 ./*.dump > SHA256SUMS)
echo "$dir"
