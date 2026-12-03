#!/bin/bash
# Restarts the Gitea container after 3 failed health checks in a row.
CONTAINER="${CONTAINER:-gitea}"
URL="${URL:-http://127.0.0.1:3030/api/healthz}"
STATE=/run/gitea-watchdog.fails

if curl -sf -m 10 -o /dev/null "$URL"; then
  echo 0 > "$STATE"; exit 0
fi
fails=$(( $(cat "$STATE" 2>/dev/null || echo 0) + 1 ))
echo "$fails" > "$STATE"
echo "health check failed ($fails/3)"
if [ "$fails" -ge 3 ]; then
  echo "restarting $CONTAINER"
  docker restart "$CONTAINER" && echo 0 > "$STATE"
fi
