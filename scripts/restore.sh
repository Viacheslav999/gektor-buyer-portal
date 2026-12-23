#!/usr/bin/env bash
set -euo pipefail
dir="${1:?pass backup directory}"
(cd "$dir" && shasum -a 256 -c SHA256SUMS)
prefix="restore_$(date -u +%Y%m%d%H%M%S)"
for db in identity orders notifications; do
  target="${prefix}_$db"
  docker compose exec -T postgres createdb -U postgres -O "$db" "$target"
  docker compose exec -T postgres psql -U postgres -c "REVOKE ALL ON DATABASE $target FROM PUBLIC"
  docker compose exec -T postgres pg_restore -U postgres --role="$db" -d "$target" --single-transaction --exit-on-error --no-owner < "$dir/$db.dump"
  docker compose exec -T postgres psql -U postgres -d "$target" -Atc "select version_num from alembic_version"
  echo "$target"
done
docker compose exec -T postgres psql -U postgres -d "${prefix}_orders" -Atc 'select company,count(*),sum(total) from orders o join invoices i on o.id=i.order_id group by company'
