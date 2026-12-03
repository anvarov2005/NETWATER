# -*- mode: python ; coding: utf-8 -*-
"""
NETWATER PyInstaller Specification File
Cross-platform build specification for Windows 10/11 & Linux.
Bundles FastAPI backend, static frontend assets, and all dependencies.
"""
import os
import sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

block_cipher = None
ROOT_DIR = Path(SPECPATH).resolve()

# Collect submodules and data files
hidden_imports = [
    # Uvicorn internals
    "uvicorn",
    "uvicorn.logging",
    "uvicorn.loops",
    "uvicorn.loops.auto",
    "uvicorn.protocols",
    "uvicorn.protocols.http",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.websockets",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan",
    "uvicorn.lifespan.on",
    # Database and schemas
    "sqlalchemy.dialects.sqlite",
    "pydantic",
    "pydantic_settings",
    # Reporting & exports
    "openpyxl",
    "reportlab",
    "reportlab.platypus",
    "reportlab.lib",
    "reportlab.pdfgen",
    "reportlab.graphics",
    # Security & auth
    "jwt",
    "bcrypt",
    # Telemetry
    "paho.mqtt.client",
]

# Additional collected submodules
hidden_imports += collect_submodules("backend.app")

# Collect static frontend assets
datas = [
    (str(ROOT_DIR / "frontend"), "frontend"),
]

# Also include reportlab data files if present
datas += collect_data_files("reportlab")

a = Analysis(
    [str(ROOT_DIR / "run.py")],
    pathex=[str(ROOT_DIR)],
    binaries=[],
    datas=datas,
    hiddenimports=hidden_imports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib"],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="NETWATER",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="NETWATER",
)
