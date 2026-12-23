#!/usr/bin/env bash
set -euo pipefail
umask 077
export TEST_MAILBOX="$(mktemp -d)/mail"
project="gektortest$$"
test_dc(){ docker compose -p "$project" -f compose.yaml -f compose.test.yaml "$@"; }
finish(){
  test_dc down -v
  python3 -c 'from pathlib import Path; import os; root=Path(os.environ["TEST_MAILBOX"]); [item.unlink() for item in root.glob("*") if item.is_file()]'
}
trap finish EXIT
test_dc up -d --build --wait postgres rabbitmq redis
for key in IDENTITY_PASSWORD ORDERS_PASSWORD NOTIFICATIONS_PASSWORD IDENTITY_MQ ORDERS_MQ NOTIFICATIONS_MQ HMAC_KEY REDIS_IDENTITY_PASSWORD REDIS_ORDERS_PASSWORD ORDERS_IDENTITY_KEY NOTIFICATIONS_IDENTITY_KEY IDENTITY_EVENT_KEY ORDERS_EVENT_KEY; do
  value=$(grep "^$key=" .env | cut -d= -f2-)
  [[ -n "$value" ]] && export "$key=$value"
done
export ENVIRONMENT=test PUBLIC_APP_URL=http://localhost:5183 REDIS_URL="redis://identity:$REDIS_IDENTITY_PASSWORD@127.0.0.1:45389" IDENTITY_URL=http://127.0.0.1:8111
unset RESEND_API_KEY
for svc in identity orders notifications; do
  name=$(echo "$svc" | tr '[:lower:]' '[:upper:]')
  p="${name}_PASSWORD"
  m="${name}_MQ"
  export "${name}_DATABASE_URL=postgresql+psycopg://$svc:${!p}@127.0.0.1:45439/$svc"
  export "${name}_AMQP_URL=amqp://$svc:${!m}@127.0.0.1:45689/gektor"
done
bash scripts/test-stack.sh
