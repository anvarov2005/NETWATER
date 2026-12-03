@echo off
REM ==============================================================================
REM NETWATER Windows Launcher
REM Starts the local FastAPI server and launches your default web browser.
REM ==============================================================================

title NETWATER - Smart Water SCADA & Network Simulator
cd /d "%~dp0"

echo ==================================================================
echo    NETWATER - Smart Water SCADA & Network Simulator
echo    Platform: Windows 10 / Windows 11
echo ==================================================================

REM Check if virtual environment exists
if not exist ".venv\Scripts\activate.bat" (
    echo [!] Virtual environment (.venv) was not found!
    echo.
    echo Please run the setup script first:
    echo    setup_windows.bat
    echo.
    pause
    exit /b 1
)

REM Activate virtual environment
call .venv\Scripts\activate.bat

REM Run application entrypoint with all forwarded arguments
python run.py %*

if %ERRORLEVEL% neq 0 (
    echo.
    echo [!] Server exited with error code %ERRORLEVEL%.
    pause
)
