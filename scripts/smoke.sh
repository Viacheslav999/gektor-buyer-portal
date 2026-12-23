#!/usr/bin/env bash
set -euo pipefail
url="${1:-http://localhost:8080}"
curl -fsS --retry 8 --retry-all-errors --retry-delay 1 "$url/" | grep -q 'Гектор'
curl -fsS "$url/api/v1/demo/order" | python3 -c 'import json,sys; d=json.load(sys.stdin); assert (d["number"],d["processedCount"],len(d["items"]),d["totalKopecks"])==("853933",9,10,13178600)'
hash=$(curl -fsS "$url/api/v1/demo/invoice/download" | shasum -a 256 | cut -d' ' -f1)
test "$hash" = "$(head -1 contracts/source.sha256 | cut -d' ' -f1)"
for path in internal/member metrics api/v1/orders/853933; do
 code=$(curl -sS -o /dev/null -w "%{http_code}" "$url/$path")
 [[ $code == 401 || $code == 404 ]]
done
echo "Smoke OK, SHA-256 $hash"
