@echo off
REM NETWATER Local Development Runner (Windows 10/11)
cd /d "%~dp0\.."

if exist ".venv\Scripts\activate.bat" (
    call .venv\Scripts\activate.bat
)

python run.py
pause
