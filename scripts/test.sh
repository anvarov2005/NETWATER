#!/usr/bin/env bash
# NETWATER Automated Test Runner (Linux / Kali Linux)
set -e

DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )/.." >/dev/null 2>&1 && pwd )"
cd "$DIR"

if [ -d ".venv" ]; then
    source .venv/bin/activate
fi

pytest tests/ backend/tests/ -v
