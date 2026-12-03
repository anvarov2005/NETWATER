#!/usr/bin/env python3
"""
NETWATER - Desktop-Local Web Application Runner
Cross-platform entrypoint for Windows 10/11 & Kali Linux / Linux.
"""
import argparse
import os
import platform
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path

# Ensure application base directory is in sys.path
if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).resolve().parent
else:
    BASE_DIR = Path(__file__).resolve().parent

if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import uvicorn
from backend.app.config import settings
from backend.app.main import app


def get_local_ip() -> str:
    """Detects primary local IPv4 address without external traffic."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
    except Exception:
        ip = "127.0.0.1"
    finally:
        s.close()
    return ip


def parse_arguments():
    """Parses command-line arguments for network binding and options."""
    parser = argparse.ArgumentParser(
        description="NETWATER - Smart Water SCADA & Network Simulator Launcher",
        formatter_class=argparse.RawTextHelpFormatter,
    )
    parser.add_argument(
        "--host",
        type=str,
        default=os.environ.get("NETWATER_HOST", settings.HOST),
        help="Host address to bind the server (default: 127.0.0.1)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("NETWATER_PORT", settings.PORT)),
        help="Port to bind the server (default: 8000)",
    )
    parser.add_argument(
        "--lan",
        action="store_true",
        help="Enable LAN access (binds to 0.0.0.0 and allows other devices on network to connect)",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Do not automatically launch web browser on startup",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"NETWATER v{settings.APP_VERSION}",
    )
    return parser.parse_args()


def main():
    args = parse_arguments()

    host = "0.0.0.0" if args.lan else args.host
    port = args.port
    local_ip = get_local_ip()
    os_name = platform.system()
    platform_label = f"{os_name} ({platform.release()})"

    print("=" * 68)
    print("   NETWATER - Smart Water SCADA & Network Simulator")
    print(f"   Platform: {platform_label}")
    print(f"   Mode:     {'LAN Access (0.0.0.0)' if host == '0.0.0.0' else 'Local Only (127.0.0.1)'}")
    print("=" * 68)
    print(f"   -> Local URL:    http://127.0.0.1:{port}")
    if host == "0.0.0.0":
        print(f"   -> LAN URL:      http://{local_ip}:{port}")
        print("   [!] Security Notice: NETWATER is accessible across the local network.")
        print(f"       Ensure your firewall allows incoming TCP on port {port}.")
    else:
        print("   [i] Default secure local-only mode (127.0.0.1).")
        print("       To enable LAN access from other PCs/smartphones, run with: --lan")
    print("=" * 68)
    print("   Default Credentials:")
    print("     * Administrator:    admin            / Admin2026!")
    print("     * Super Admin:      superadmin       / SuperAdmin2026!")
    print("     * Water Operator:   water_operator   / WaterOp2026!")
    print("     * Network Operator: net_operator     / NetOp2026!")
    print("     * System Viewer:    viewer           / Viewer2026!")
    print("=" * 68)
    print("   [Press Ctrl+C to gracefully stop NETWATER]")
    print()

    # Browser launcher thread
    if not args.no_browser and not os.environ.get("NETWATER_NO_BROWSER"):
        def open_browser():
            time.sleep(1.2)
            target_url = f"http://127.0.0.1:{port}"
            try:
                webbrowser.open(target_url)
            except Exception:
                pass

        threading.Thread(target=open_browser, daemon=True).start()

    try:
        uvicorn.run(
            app,
            host=host,
            port=port,
            reload=False,
            log_level="info",
        )
    except KeyboardInterrupt:
        print("\n[+] NETWATER server stopped gracefully. Good bye!")
    except Exception as e:
        print(f"\n[!] Fatal error running server: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
