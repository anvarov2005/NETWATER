@echo off
REM NETWATER Automated Test Runner (Windows 10/11)
cd /d "%~dp0\.."

if exist ".venv\Scripts\activate.bat" (
    call .venv\Scripts\activate.bat
)

pytest tests/ backend/tests/ -v
pause
