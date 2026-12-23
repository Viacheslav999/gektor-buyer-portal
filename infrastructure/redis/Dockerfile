FROM redis:7.4.12-alpine
RUN apk upgrade --no-cache
COPY redis-start.sh /usr/local/bin/redis-start.sh
USER redis
