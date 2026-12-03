#!/usr/bin/env bash
# ==============================================================================
# NETWATER Setup Script for Kali Linux / Debian / Ubuntu / Linux
# Configures Python virtual environment, dependencies, and file permissions.
# ==============================================================================

set -e

# Change directory to project root
PROJECT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" >/dev/null 2>&1 && pwd )"
cd "$PROJECT_DIR"

echo "=================================================================="
echo "   NETWATER - Smart Water SCADA & Network Simulator Setup"
echo "   Platform: Kali Linux / Linux Environment"
echo "=================================================================="

# 1. Check Python 3
if ! command -v python3 &> /dev/null; then
    echo "[!] Error: python3 is not installed or not in PATH."
    echo "    On Kali Linux / Debian / Ubuntu, run:"
    echo "    sudo apt update && sudo apt install -y python3 python3-venv python3-pip"
    exit 1
fi

PYTHON_VERSION=$(python3 --version 2>&1)
echo "[+] Detected Python: $PYTHON_VERSION"

# 2. Check python3-venv availability
if ! python3 -m venv --help &> /dev/null; then
    echo "[!] Error: python3-venv module is missing."
    echo "    On Kali Linux / Debian, run:"
    echo "    sudo apt update && sudo apt install -y python3-venv"
    exit 1
fi

# 3. Create or inspect .venv
if [ ! -d ".venv" ]; then
    echo "[*] Creating Python virtual environment in .venv..."
    python3 -m venv .venv
    echo "[+] Virtual environment created."
else
    echo "[+] Virtual environment (.venv) already exists."
fi

# 4. Activate virtual environment
echo "[*] Activating virtual environment..."
source .venv/bin/activate

# 5. Upgrade pip
echo "[*] Upgrading pip package installer..."
pip install --quiet --upgrade pip

# 6. Install dependencies
echo "[*] Installing project dependencies from requirements.txt..."
pip install -r requirements.txt

# 7. Check or initialize database
echo "[*] Verifying database schema and initial roles..."
python3 -c "
from backend.app.database import engine, Base, SessionLocal
from backend.app.services.security import ensure_canonical_roles_and_users
Base.metadata.create_all(bind=engine)
db = SessionLocal()
try:
    ensure_canonical_roles_and_users(db)
finally:
    db.close()
print('[+] Database schema and canonical roles verified.')
"

# 8. Set execution permissions on shell scripts
echo "[*] Setting execution permissions on shell scripts..."
chmod +x start_linux.sh setup_linux.sh run.sh 2>/dev/null || true
if [ -d "scripts" ]; then
    chmod +x scripts/*.sh 2>/dev/null || true
fi

echo "=================================================================="
echo "   [+] NETWATER setup successfully completed!"
echo "=================================================================="
echo "   To launch NETWATER in local-only mode:"
echo "     ./start_linux.sh"
echo ""
echo "   To launch NETWATER with LAN access enabled:"
echo "     ./start_linux.sh --lan"
echo "=================================================================="
