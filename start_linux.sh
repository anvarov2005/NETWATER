#!/usr/bin/env bash
# ==============================================================================
# NETWATER Startup Script for Kali Linux / Debian / Ubuntu / Linux
# Activates virtual environment and starts the desktop-local application server.
# ==============================================================================

set -e

# Change directory to project root
PROJECT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" >/dev/null 2>&1 && pwd )"
cd "$PROJECT_DIR"

# Check if .venv exists
if [ ! -f ".venv/bin/activate" ]; then
    echo "[!] Virtual environment (.venv) not found!"
    echo "    Please run the setup script first:"
    echo "    ./setup_linux.sh"
    exit 1
fi

# Activate virtual environment
source .venv/bin/activate

# Execute application runner with all forwarded arguments
exec python3 run.py "$@"
