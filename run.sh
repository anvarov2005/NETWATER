#!/usr/bin/env bash
# NETWATER Launch Script (Forwarding to start_linux.sh)
DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" >/dev/null 2>&1 && pwd )"
exec "$DIR/start_linux.sh" "$@"
