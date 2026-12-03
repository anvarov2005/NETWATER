@echo off
REM NETWATER Backup Script for Windows
title NETWATER - Database Backup
cd /d "%~dp0\.."

if exist ".venv\Scripts\activate.bat" (
    call .venv\Scripts\activate.bat
)

python scripts\backup_db.py %*
pause
