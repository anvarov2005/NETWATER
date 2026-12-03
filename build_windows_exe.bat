@echo off
REM ==============================================================================
REM NETWATER Standalone Windows Executable Builder (PyInstaller)
REM Builds dist\NETWATER\NETWATER.exe with embedded frontend assets and dependencies.
REM ==============================================================================

title NETWATER - Standalone Executable Builder
cd /d "%~dp0"

echo ==================================================================
echo    NETWATER - Windows Executable Builder
echo ==================================================================
echo.

if exist ".venv\Scripts\activate.bat" (
    call .venv\Scripts\activate.bat
) else (
    echo [!] Virtual environment not found. Building with system Python.
)

REM Verify PyInstaller is installed
python -c "import PyInstaller" >nul 2>&1
if %ERRORLEVEL% neq 0 (
    echo [*] Installing PyInstaller...
    pip install pyinstaller
)

echo [*] Building standalone executable using netwater.spec...
pyinstaller --clean -y netwater.spec
if %ERRORLEVEL% neq 0 (
    echo [!] PyInstaller build failed! Review errors above.
    pause
    exit /b 1
)

REM Copy default database into dist/NETWATER if not already present
if not exist "dist\NETWATER\netwater.db" (
    if exist "netwater.db" (
        echo [*] Copying initial netwater.db into distribution folder...
        copy "netwater.db" "dist\NETWATER\netwater.db" >nul
    )
)

REM Create a quick launcher helper in the dist folder
(
echo @echo off
echo title NETWATER Executable Launcher
echo cd /d "%%~dp0"
echo NETWATER.exe %%*
echo if %%ERRORLEVEL%% neq 0 pause
) > "dist\NETWATER\START_NETWATER.bat"

echo.
echo ==================================================================
echo    [+] Executable build complete!
echo    Output directory: dist\NETWATER\
echo    Binary file:      dist\NETWATER\NETWATER.exe
echo    Quick launcher:   dist\NETWATER\START_NETWATER.bat
echo ==================================================================
pause
