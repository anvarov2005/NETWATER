# NETWATER — Smart Water SCADA & Industrial Network Simulator

**NETWATER** is an enterprise-grade, cross-platform desktop-local web application that simulates a municipal water distribution network, virtual sensors, hydraulic physics, optical subscriber access (FTTH/GPON), and industrial SCADA OT network topology.

Designed specifically to run **entirely on a single machine without external cloud dependencies or physical hardware** (no physical sensors, microcontrollers, optical transceivers, or physical routers required).

---

## 🌟 Key Subsystems & Capabilities

1. **Virtual Water Sensor Engine (VSE)**
   - High-fidelity software simulation of municipal water dynamics:
     - Real-time flow rate ($L/\text{min}$), total volume ($L$), and cumulative consumption ($m^3$).
     - Simulated dynamic pressure ($2.0 - 4.5\text{ bar}$) with Bernoulli flow velocity drops.
     - Realistic diurnal consumption modeling: Morning peak, daytime steady, evening peak, and night baseflow.
     - Deterministic scenario testing and fault injection: continuous flow, sudden consumption spikes, pipe bursts, and communication failure.

2. **Subscriber Access Network (FTTH / GPON)**
   - Pure software simulation of Optical Line Terminals (OLTs), PON ports, and Optical Network Units (ONUs/ONTs).
   - Optical link budget calculations (transmitter power, receiver sensitivity, fiber attenuation at $0.35\text{ dB/km}$, and splitter insertion losses).
   - All optical parameters clearly identified with `is_simulated: true`.

3. **Intelligent Water Anomaly & Leak Detection Engine**
   - 6 configurable heuristic detection rules: continuous flow, nighttime anomaly, sudden spike / burst risk, unusual diurnal consumption deviation, pressure drop, and meter communication timeout.
   - Severity classification: `Information`, `Warning`, `Critical`.
   - Adheres to academic terminology: Identifies probabilistic anomalies as **"suspected leak"**.
   - Prescriptive field inspection instructions for utility maintenance crews.

4. **IP & Subnet Calculation Laboratory**
   - RFC-compliant IPv4 validation, CIDR notation, subnet mask calculations, network and broadcast addresses, and usable host count calculation.
   - Variable-Length Subnet Masking (VLSM) division.
   - Virtual Local Area Network (VLAN) assignment to virtual switch ports with strict Layer-2 isolation.
   - Virtual DHCP address pool simulation with lease allocation and exhaustion safeguards.

5. **Industrial Network Simulator & Diagnostics**
   - Interactive topology editor with drag-and-drop layout manipulation.
   - Software-defined Layer-2 and Layer-3 network nodes (core routers, industrial switches, access points, OLTs, sensors).
   - In-process ICMP Ping simulation (latency and packet loss) and Traceroute hop analysis.
   - Port disable/enable, link degradation, node restart, blackout simulation, and self-healing convergence.

6. **Subscriber, Building & Apartment Management**
   - Hierarchical property model: Buildings $\rightarrow$ Floors $\rightarrow$ Apartments $\rightarrow$ Subscribers $\rightarrow$ Water Meters.
   - Realistic pre-seeded sample data for a five-floor building with 20 residential apartments.
   - Subscriber search, filtering, individual dossiers, and apartment audit logs.

7. **Multi-Format Reporting & Export Engine**
   - 8 comprehensive report types: Daily Consumption, Monthly Consumption, Apartment Comparison, Building Consumption, Water Anomaly Log, Network Device Inventory, Subscriber Registry, and Network Simulation Diagnostics.
   - **PDF Export**: ReportLab vector PDF with corporate Netwater styling, metadata summaries, and landscape tables.
   - **Excel Export**: Multi-sheet formatted workbooks via `openpyxl`.
   - **CSV Export**: RFC 4180 UTF-8 with Byte Order Mark (BOM) for direct Microsoft Excel compatibility.

8. **Real-Time WebSocket Monitoring**
   - Bi-directional event-driven WebSocket channels for live telemetry feeds, simulation ticks, and alert broadcasting.
   - Resilient client reconnection handling and in-memory connection manager.

9. **Role-Based Access Control (RBAC)**
   - Cryptographically secure PBKDF2-HMAC-SHA256 password hashing and JWT authentication.
   - 5 Granular Roles: `admin`, `engineer`, `operator`, `billing_officer`, `viewer`.

---

## 💻 Cross-Platform Local Deployment

NETWATER requires no external cloud infrastructure and runs locally on `127.0.0.1:8000` by default.

### Platform Support Matrix:
| Feature | Windows 10 / Windows 11 | Kali Linux / Debian / Ubuntu |
| :--- | :--- | :--- |
| **Python Requirement** | Python 3.10 – 3.14 (64-bit) | Python 3.10 – 3.14 (64-bit) |
| **Setup Script** | [setup_windows.bat](file:///home/anvarrov/NETWATER/setup_windows.bat) | [setup_linux.sh](file:///home/anvarrov/NETWATER/setup_linux.sh) |
| **Startup Script** | [start_windows.bat](file:///home/anvarrov/NETWATER/start_windows.bat) | [start_linux.sh](file:///home/anvarrov/NETWATER/start_linux.sh) |
| **LAN Access** | `start_windows.bat --lan` | `./start_linux.sh --lan` |
| **Standalone Executable** | [build_windows_exe.bat](file:///home/anvarrov/NETWATER/build_windows_exe.bat) | `dist/NETWATER/NETWATER` |
| **Database Backup** | `scripts\backup.bat` | `./scripts/backup.sh` |
| **Database Restore** | `scripts\restore.bat` | `./scripts/restore.sh` |

---

### Windows 10/11 Deployment Instructions

#### 1. Prerequisites
- Download and install Python from [python.org](https://www.python.org/downloads/).
- **Critical**: Check the option **"Add python.exe to PATH"** during installation.

#### 2. First-Time Setup
Double-click `setup_windows.bat` or run in Command Prompt:
```cmd
setup_windows.bat
```
This script will:
- Verify Python and pip.
- Create an isolated virtual environment in `.venv\`.
- Upgrade pip and install all required dependencies from `requirements.txt`.
- Initialize `netwater.db` schema and default roles.

#### 3. Launching NETWATER
- **Default Local Mode (127.0.0.1)**:  
  Double-click `start_windows.bat`  
  Your default web browser will open automatically at `http://127.0.0.1:8000`.
- **LAN Access Mode (Optional)**:  
  To allow other laptops, tablets, or smartphones on your Wi-Fi/LAN to access NETWATER:
  ```cmd
  start_windows.bat --lan
  ```
  The console will display the local network URL (e.g. `http://192.168.1.105:8000`).

#### 4. Building Windows Standalone Executable (PyInstaller)
To package NETWATER as a portable executable:
```cmd
build_windows_exe.bat
```
This outputs `dist\NETWATER\NETWATER.exe` containing embedded frontend assets and runtime dependencies.

---

### Kali Linux / Linux Deployment Instructions

#### 1. Prerequisites
On Kali Linux, Debian, or Ubuntu:
```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip
```

#### 2. First-Time Setup
Run the automated Linux setup script:
```bash
./setup_linux.sh
```
This script will:
- Check Python 3 and the `venv` module.
- Create `.venv` and install all dependencies.
- Ensure executable permissions (`chmod +x`) on all `.sh` scripts.
- Verify and initialize database tables.

#### 3. Launching NETWATER
- **Default Local Mode (127.0.0.1)**:
  ```bash
  ./start_linux.sh
  ```
  Automatically starts the server and launches your default web browser at `http://127.0.0.1:8000`.
- **LAN Access Mode (Optional)**:
  ```bash
  ./start_linux.sh --lan
  ```
  Binds to `0.0.0.0` and displays your machine's LAN IP address.
- **Headless Mode (SSH / Remote Server)**:
  ```bash
  ./start_linux.sh --no-browser
  ```

---

## 🔐 Default User Roles & Credentials

The platform is pre-configured with 5 canonical RBAC accounts:

| Role | Username | Default Password | Permissions |
| :--- | :--- | :--- | :--- |
| **Super Administrator** | `superadmin` | `SuperAdmin2026!` | Full root administrative control over all subsystems |
| **Administrator** | `admin` | `Admin2026!` | System administration, user management, and operational configuration |
| **Water Operator** | `water_operator` | `WaterOp2026!` | SCADA water monitoring, hydraulic valve actuation, leak mitigation |
| **Network Operator** | `net_operator` | `NetOp2026!` | OT network topology supervision, router/switch config, port toggling |
| **System Viewer** | `viewer` | `Viewer2026!` | Read-only access across all monitoring views |

---

## 🗄️ Database Backup & Restore

NETWATER includes an atomic SQLite online backup and restore utility that safely captures consistent snapshots even while the simulation is actively generating readings:

### Creating a Point-in-Time Backup:
- **Windows**:
  ```cmd
  scripts\backup.bat
  ```
- **Linux**:
  ```bash
  ./scripts/backup.sh
  ```
Backups are saved to `backups/netwater_backup_YYYYMMDD_HHMMSS.db` along with a `.db.sha256` integrity checksum.

### Restoring from Backup:
- **Windows**:
  ```cmd
  scripts\restore.bat --latest --force
  ```
- **Linux**:
  ```bash
  ./scripts/restore.sh --latest --force
  ```
*Safety Guarantee*: The restore utility automatically creates a `pre_restore_safety_*.db` snapshot of the active database before overwriting it.

---

## 🧪 Automated Regression Test Suite

Run the complete test suite with:
```bash
.venv/bin/pytest -v
```
**Verification Results**:
- **Total Test Cases**: **249**
- **Passing**: **249 (100%)**
- **Failing**: **0**
- **Skipped**: **0**

For full audit breakdown, refer to the [Quality Assurance Audit Report](file:///home/anvarrov/.gemini/antigravity-cli/brain/e6838a27-6050-4b67-84fa-c8198841d39f/netwater_qa_audit_report.md).

---

## 🛠️ Troubleshooting

If you encounter port conflicts, firewall blocks, or missing dependencies, consult the comprehensive [Troubleshooting Guide](file:///home/anvarrov/NETWATER/docs/TROUBLESHOOTING.md).
