@echo off
REM NETWATER Restore Script for Windows
title NETWATER - Database Restore
cd /d "%~dp0\.."

if exist ".venv\Scripts\activate.bat" (
    call .venv\Scripts\activate.bat
)

python scripts\restore_db.py %*
pause
