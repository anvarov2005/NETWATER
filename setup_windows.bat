@echo off
REM ==============================================================================
REM NETWATER Setup Script for Windows 10/11
REM Configures Python virtual environment, dependencies, and database schema.
REM ==============================================================================

title NETWATER - Windows Environment Setup
cd /d "%~dp0"

echo ==================================================================
echo    NETWATER - Smart Water SCADA & Network Simulator Setup
echo    Platform: Windows 10 / Windows 11
echo ==================================================================
echo.

REM 1. Check if Python is installed and available in PATH
where python >nul 2>&1
if %ERRORLEVEL% neq 0 (
    echo [!] ERROR: Python was not found in your system PATH!
    echo.
    echo Please install Python 3.10, 3.11, or 3.12 from:
    echo    https://www.python.org/downloads/
    echo.
    echo [IMPORTANT] During installation, make sure to check the box:
    echo    "Add python.exe to PATH"
    echo.
    pause
    exit /b 1
)

for /f "tokens=*" %%i in ('python --version') do set PYTHON_VER=%%i
echo [+] Found: %PYTHON_VER%

REM 2. Create Python virtual environment if not present
if not exist ".venv\Scripts\activate.bat" (
    echo [*] Creating virtual environment (.venv)...
    python -m venv .venv
    if %ERRORLEVEL% neq 0 (
        echo [!] Failed to create virtual environment. Ensure the virtualenv package is available.
        pause
        exit /b 1
    )
    echo [+] Virtual environment (.venv) created successfully.
) else (
    echo [+] Virtual environment (.venv) already exists.
)

REM 3. Activate virtual environment
echo [*] Activating virtual environment...
call .venv\Scripts\activate.bat

REM 4. Upgrade pip
echo [*] Upgrading pip...
python -m pip install --quiet --upgrade pip

REM 5. Install dependencies
echo [*] Installing dependencies from requirements.txt...
pip install -r requirements.txt
if %ERRORLEVEL% neq 0 (
    echo [!] Error installing dependencies. Please check your internet connection or proxy.
    pause
    exit /b 1
)

REM 6. Verify and initialize database
echo [*] Verifying database schema and initial roles...
python -c "from backend.app.database import engine, Base, SessionLocal; from backend.app.services.security import ensure_canonical_roles_and_users; Base.metadata.create_all(bind=engine); db = SessionLocal(); ensure_canonical_roles_and_users(db); db.close(); print('[+] Database verified successfully.')"
if %ERRORLEVEL% neq 0 (
    echo [!] Database verification encountered an issue.
    pause
    exit /b 1
)

echo.
echo ==================================================================
echo    [+] NETWATER setup successfully completed on Windows!
echo ==================================================================
echo.
echo    To launch NETWATER:
echo      Double-click "start_windows.bat"
echo.
echo    To launch with LAN access enabled (other devices on Wi-Fi/LAN):
echo      start_windows.bat --lan
echo.
echo ==================================================================
pause
