# NETWATER — Cross-Platform Troubleshooting & Diagnostics Guide

This document provides resolutions for common setup, operational, and network issues encountered when deploying NETWATER on **Windows 10/11** and **Kali Linux / Debian / Ubuntu**.

---

## Table of Contents
1. [Windows 10/11 Issues](#1-windows-1011-issues)
2. [Kali Linux / Linux Issues](#2-kali-linux--linux-issues)
3. [Network & LAN Connectivity](#3-network--lan-connectivity)
4. [Database & Storage Issues](#4-database--storage-issues)
5. [Reporting & Document Export Issues](#5-reporting--document-export-issues)
6. [PyInstaller Standalone Executable Issues](#6-pyinstaller-standalone-executable-issues)

---

## 1. Windows 10/11 Issues

### 1.1 "python is not recognized as an internal or external command"
* **Cause**: Python was installed without enabling the system PATH environment variable option.
* **Resolution**:
  1. Download the latest Python installer from [python.org](https://www.python.org/downloads/).
  2. Launch the installer and **check the box: "Add python.exe to PATH"**.
  3. Click "Customize installation" -> Ensure "pip" and "Add Python to environment variables" are checked.
  4. Complete installation, close all open Command Prompt / PowerShell windows, and reopen.
  5. Verify by typing `python --version` in Command Prompt.

### 1.2 PowerShell Execution Policy Prevents `.venv` Activation
* **Error**: `File ...\Activate.ps1 cannot be loaded because running scripts is disabled on this system.`
* **Resolution**:
  Run PowerShell and temporarily grant script execution permissions for the current session:
  ```powershell
  Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
  .\.venv\Scripts\Activate.ps1
  ```
  Alternatively, use the provided `start_windows.bat` in standard Windows Command Prompt (`cmd.exe`), which bypasses PowerShell script execution policies.

### 1.3 Port 8000 Already in Use (`[Errno 10048]`)
* **Error**: `ERROR: [Errno 10048] error while attempting to bind on address ('127.0.0.1', 8000): only one usage of each socket address is normally permitted.`
* **Resolution**:
  Another application (or a previous NETWATER process) is occupying port 8000.
  - **Option A: Run NETWATER on an alternate port**:
    ```cmd
    start_windows.bat --port 8080
    ```
  - **Option B: Terminate the occupying process**:
    ```cmd
    netstat -ano | findstr :8000
    ```
    Note the PID (the number at the right end of the line) and terminate it:
    ```cmd
    taskkill /PID <PID> /F
    ```

---

## 2. Kali Linux / Linux Issues

### 2.1 Missing `python3-venv` on Debian / Kali Linux
* **Error**: `Error: python3-venv module is missing.` or `The virtual environment was not created successfully because ensurepip is not available.`
* **Resolution**:
  Debian and Kali Linux package `venv` separately from core Python. Install required build prerequisites:
  ```bash
  sudo apt update
  sudo apt install -y python3 python3-venv python3-pip python3-dev
  ./setup_linux.sh
  ```

### 2.2 "Permission denied" When Executing Scripts
* **Error**: `bash: ./start_linux.sh: Permission denied`
* **Resolution**:
  Grant execution permissions to all shell scripts in the repository:
  ```bash
  chmod +x start_linux.sh setup_linux.sh run.sh scripts/*.sh
  ```

### 2.3 Headless Linux / SSH Session (No Desktop GUI)
* **Issue**: In headless servers or remote SSH sessions without an X11 / Wayland display server, `webbrowser.open()` will attempt to launch a graphical browser and print a benign console warning.
* **Resolution**:
  Run NETWATER with the `--no-browser` flag:
  ```bash
  ./start_linux.sh --no-browser
  ```
  Or export the environment variable:
  ```bash
  export NETWATER_NO_BROWSER=1
  ./start_linux.sh
  ```

### 2.4 Port 8000 Occupied on Linux
* **Error**: `OSError: [Errno 98] Address already in use`
* **Resolution**:
  Check which process is listening on port 8000:
  ```bash
  lsof -i :8000
  ```
  Terminate the previous background process:
  ```bash
  fuser -k 8000/tcp
  ```
  Or specify a different port:
  ```bash
  ./start_linux.sh --port 8080
  ```

---

## 3. Network & LAN Connectivity

### 3.1 Cannot Connect from Smartphone or Another Laptop on LAN
* **Cause**: By default, NETWATER binds exclusively to loopback `127.0.0.1` for local device security. In this mode, external devices cannot access the application.
* **Resolution**:
  1. Start NETWATER with the `--lan` parameter:
     - On Windows: `start_windows.bat --lan`
     - On Linux: `./start_linux.sh --lan`
  2. The console will display your detected local network address, e.g.:
     ```text
     -> Local URL: http://127.0.0.1:8000
     -> LAN URL:   http://192.168.1.105:8000
     ```
  3. Ensure both devices are connected to the same Wi-Fi router or subnet.
  4. On the client device, navigate to `http://<your-lan-ip>:8000`.

### 3.2 Firewall Blocking Inbound Port 8000
* **Windows Firewall**:
  1. Open **Windows Defender Firewall with Advanced Security**.
  2. Select **Inbound Rules** -> **New Rule...**
  3. Choose **Port** -> **TCP** -> Specific local ports: `8000`.
  4. Select **Allow the connection** -> Check **Private** (and Domain if applicable).
  5. Name the rule `NETWATER Local SCADA` and click **Finish**.
* **Linux (ufw)**:
  ```bash
  sudo ufw allow 8000/tcp comment "NETWATER SCADA"
  ```
* **Linux (iptables / nftables)**:
  ```bash
  sudo iptables -A INPUT -p tcp --dport 8000 -j ACCEPT
  ```

---

## 4. Database & Storage Issues

### 4.1 SQLite "database is locked"
* **Cause**: SQLite allows multiple simultaneous readers, but only one writer at a time. The NETWATER backend uses Write-Ahead Logging (`PRAGMA journal_mode=WAL;`), which virtually eliminates concurrency locks. However, external tools (like DB Browser for SQLite) holding exclusive uncommitted locks can cause timeouts.
* **Resolution**:
  1. Close external SQLite viewers or table editing utilities.
  2. Restart NETWATER cleanly.
  3. Run online point-in-time backup:
     - Windows: `scripts\backup.bat`
     - Linux: `./scripts/backup.sh`

### 4.2 Recovering from Database Corruption or Data Reset
* **Action**:
  NETWATER includes automated pre-restore safety snapshots and atomic rollback:
  ```bash
  # Restore the latest verified backup:
  python3 scripts/restore_db.py --latest --force

  # Or restore a specific backup file:
  python3 scripts/restore_db.py backups/netwater_backup_20261116_223041.db
  ```
  All backups are verified with `PRAGMA integrity_check` and stored with SHA-256 checksums in `backups/`.

---

## 5. Reporting & Document Export Issues

### 5.1 PDF Export Font or Header Issues
* **Symptom**: Error when generating PDF reports via ReportLab.
* **Check**:
  Verify ReportLab is installed in your active virtual environment:
  ```bash
  python3 -c "import reportlab; print(reportlab.__version__)"
  ```
  If missing:
  ```bash
  pip install reportlab
  ```
  NETWATER uses standard built-in Helvetica / Helvetica-Bold typography, avoiding external TrueType font (.ttf) filesystem dependencies.

### 5.2 Excel XLSX Export Formatting
* **Check**:
  Verify openpyxl is installed:
  ```bash
  python3 -c "import openpyxl; print(openpyxl.__version__)"
  ```
  If missing:
  ```bash
  pip install openpyxl
  ```

---

## 6. PyInstaller Standalone Executable Issues

### 6.1 Antivirus / Windows Defender Heuristic False Positive
* **Symptom**: Windows Defender flags `NETWATER.exe` with a generic `Trojan:Win32/Wacatac` heuristic warning.
* **Explanation**: PyInstaller extracts Python bytecode and runtime libraries into a temporary directory at runtime. Unsigned binaries packaged with PyInstaller frequently trigger generic machine-learning heuristics in commercial antivirus engines.
* **Resolution**:
  - Add `dist\NETWATER\` to your Windows Defender Exclusion List.
  - Alternatively, run NETWATER directly via Python virtual environment with `start_windows.bat`, which executes clean, unbundled `.py` source files and never triggers binary heuristic false positives.

### 6.2 Executable Fails to Find `frontend/` Assets
* **Cause**: Launching `NETWATER.exe` from outside its distribution directory without preserving relative folder structures.
* **Resolution**:
  Always execute `NETWATER.exe` from inside `dist\NETWATER\`, or use the provided `START_NETWATER.bat` helper in that folder.
