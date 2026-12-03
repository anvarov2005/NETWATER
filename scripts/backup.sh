#!/usr/bin/env bash
# NETWATER Backup Script for Linux / Kali Linux
set -e

DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )/.." >/dev/null 2>&1 && pwd )"
cd "$DIR"

if [ -f ".venv/bin/activate" ]; then
    source .venv/bin/activate
fi

python3 scripts/backup_db.py "$@"
