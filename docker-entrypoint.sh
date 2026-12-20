#!/bin/sh
# Starts as root only long enough to make the data folder writable, then
# drops to the unprivileged "app" user. Hosts such as Railway mount volumes
# owned by root, so a fixed build-time chown isn't enough.
set -e
DATA="${SEKEYURE_DATA_DIR:-/data}"

if [ "$(id -u)" = "0" ]; then
    mkdir -p "$DATA"
    chown -R app:app "$DATA"
    exec setpriv --reuid=app --regid=app --init-groups "$@"
fi

exec "$@"   # already unprivileged (for example docker run --user)