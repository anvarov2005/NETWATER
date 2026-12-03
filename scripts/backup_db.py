#!/usr/bin/env python3
"""
NETWATER Database Backup Utility
Creates an atomic, online, point-in-time backup of the SQLite database
even while the server and simulation engine are running.
"""
import argparse
import hashlib
import os
import sqlite3
import sys
import time
from datetime import datetime
from pathlib import Path

# Resolve paths
BASE_DIR = Path(__file__).resolve().parent.parent
DB_FILE = BASE_DIR / "netwater.db"
DEFAULT_BACKUP_DIR = BASE_DIR / "backups"


def calculate_sha256(filepath: Path) -> str:
    """Calculates SHA-256 checksum of a file."""
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def get_db_stats(db_path: Path) -> dict:
    """Collects table count and total record estimates."""
    stats = {"tables": 0, "size_bytes": os.path.getsize(db_path)}
    conn = sqlite3.connect(str(db_path))
    try:
        cur = conn.cursor()
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';")
        tables = [row[0] for row in cur.fetchall()]
        stats["tables"] = len(tables)
        total_rows = 0
        for table in tables:
            try:
                cur.execute(f"SELECT count(*) FROM \"{table}\";")
                total_rows += cur.fetchone()[0]
            except Exception:
                pass
        stats["total_rows"] = total_rows
    finally:
        conn.close()
    return stats


def perform_backup(source_db: Path, backup_path: Path) -> bool:
    """Performs online SQLite backup using backup API."""
    if not source_db.exists():
        print(f"[!] Source database not found: {source_db}", file=sys.stderr)
        return False

    backup_path.parent.mkdir(parents=True, exist_ok=True)
    temp_backup = backup_path.with_suffix(".tmp")

    print(f"[*] Starting atomic backup from: {source_db.name}")
    print(f"[*] Target destination: {backup_path.resolve()}")

    start_time = time.time()
    source_conn = sqlite3.connect(str(source_db))
    dest_conn = sqlite3.connect(str(temp_backup))

    try:
        # Use SQLite Online Backup API (thread-safe, WAL-safe)
        with dest_conn:
            source_conn.backup(dest_conn, pages=250, sleep=0.01)
    finally:
        dest_conn.close()
        source_conn.close()

    # Verify backup integrity
    verify_conn = sqlite3.connect(str(temp_backup))
    try:
        cur = verify_conn.cursor()
        cur.execute("PRAGMA integrity_check;")
        check_result = cur.fetchone()[0]
        if check_result != "ok":
            print(f"[!] Backup integrity check failed: {check_result}", file=sys.stderr)
            if temp_backup.exists():
                temp_backup.unlink()
            return False
    finally:
        verify_conn.close()

    # Move temp backup to final destination
    if backup_path.exists():
        backup_path.unlink()
    temp_backup.rename(backup_path)

    elapsed = time.time() - start_time
    checksum = calculate_sha256(backup_path)
    stats = get_db_stats(backup_path)

    # Save companion checksum file
    checksum_file = backup_path.with_suffix(".db.sha256")
    checksum_file.write_text(f"{checksum}  {backup_path.name}\n")

    print(f"[+] Backup completed successfully in {elapsed:.2f}s!")
    print(f"    - File:       {backup_path.name}")
    print(f"    - Size:       {stats['size_bytes'] / (1024 * 1024):.2f} MB")
    print(f"    - Tables:     {stats['tables']}")
    print(f"    - Total Rows: {stats['total_rows']:,}")
    print(f"    - SHA256:     {checksum[:16]}...{checksum[-8:]}")
    return True


def prune_old_backups(backup_dir: Path, keep_count: int):
    """Keeps the most recent N backups, removing older ones."""
    if keep_count <= 0:
        return
    backups = sorted(backup_dir.glob("netwater_backup_*.db"), key=os.path.getmtime, reverse=True)
    if len(backups) > keep_count:
        print(f"[*] Pruning old backups (keeping {keep_count} latest)...")
        for old_backup in backups[keep_count:]:
            sha_file = old_backup.with_suffix(".db.sha256")
            print(f"    - Removing: {old_backup.name}")
            old_backup.unlink(missing_ok=True)
            if sha_file.exists():
                sha_file.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description="NETWATER SQLite Database Backup Utility")
    parser.add_argument(
        "-o", "--output",
        type=Path,
        help="Custom backup output file path (default: backups/netwater_backup_YYYYMMDD_HHMMSS.db)"
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=DB_FILE,
        help="Path to source netwater.db (default: repository root)"
    )
    parser.add_argument(
        "--keep",
        type=int,
        default=0,
        help="Number of latest backups to retain (prunes older ones, default: 0 keeps all)"
    )
    args = parser.parse_args()

    if args.output:
        backup_file = args.output
    else:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_file = DEFAULT_BACKUP_DIR / f"netwater_backup_{timestamp}.db"

    success = perform_backup(args.db, backup_file)
    if success and args.keep > 0:
        prune_old_backups(DEFAULT_BACKUP_DIR, args.keep)

    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
