#!/bin/sh
set -eu
umask 077

acl=$(mktemp /tmp/redis-acl.XXXXXX)

cat > "$acl" <<EOF
user default off
user health on >${REDIS_HEALTH_PASSWORD} -@all +ping
user identity on >${REDIS_IDENTITY_PASSWORD} ~rate:* -@all +ping +incr +incrby +expire +multi +exec +discard +client|setinfo
user orders on >${REDIS_ORDERS_PASSWORD} ~gektor:orders:demo:* &gektor:orders:events:* -@all +ping +get +set +publish +subscribe +unsubscribe +client|setinfo
EOF

unset REDIS_IDENTITY_PASSWORD
unset REDIS_ORDERS_PASSWORD
unset REDIS_HEALTH_PASSWORD

exec redis-server \
    --aclfile "$acl" \
    --maxmemory 96mb \
    --maxmemory-policy noeviction \
    --save ''
