#!/usr/bin/env python3
"""
NETWATER Database Restore Utility
Safely restores an SQLite backup into netwater.db with pre-restore safety snapshot
and post-restore integrity verification.
"""
import argparse
import os
import shutil
import sqlite3
import sys
import time
from datetime import datetime
from pathlib import Path

# Resolve paths
BASE_DIR = Path(__file__).resolve().parent.parent
DB_FILE = BASE_DIR / "netwater.db"
DEFAULT_BACKUP_DIR = BASE_DIR / "backups"


def verify_sqlite_file(file_path: Path) -> bool:
    """Verifies that the file exists and passes SQLite integrity checks."""
    if not file_path.exists():
        print(f"[!] File not found: {file_path}", file=sys.stderr)
        return False

    try:
        conn = sqlite3.connect(f"file:{file_path}?mode=ro", uri=True)
        cur = conn.cursor()
        cur.execute("PRAGMA quick_check;")
        res = cur.fetchone()[0]
        conn.close()
        return res == "ok"
    except Exception as e:
        print(f"[!] SQLite verification failed for {file_path}: {e}", file=sys.stderr)
        return False


def get_latest_backup(backup_dir: Path) -> Path | None:
    """Finds the most recent backup in the backup directory."""
    if not backup_dir.exists():
        return None
    backups = sorted(backup_dir.glob("netwater_backup_*.db"), key=os.path.getmtime, reverse=True)
    return backups[0] if backups else None


def perform_restore(backup_file: Path, target_db: Path, force: bool = False) -> bool:
    """Restores database from backup file with safety snapshot."""
    print("=" * 64)
    print("   NETWATER Database Restore Utility")
    print("=" * 64)
    print(f"[*] Candidate backup file: {backup_file.resolve()}")
    print(f"[*] Target database:       {target_db.resolve()}")

    # 1. Verify candidate backup
    print("[*] Verifying candidate backup integrity...")
    if not verify_sqlite_file(backup_file):
        print("[!] Candidate file is corrupted or not a valid SQLite database! Aborting restore.", file=sys.stderr)
        return False
    print("[+] Candidate backup passed integrity check.")

    # 2. Confirmation prompt if interactive
    if not force:
        print("\n[!] WARNING: Restoring will overwrite the current live database.")
        confirmation = input("    Are you sure you want to proceed? [y/N]: ").strip().lower()
        if confirmation not in ("y", "yes"):
            print("[*] Restore cancelled by user.")
            return False

    # 3. Create pre-restore safety snapshot of the target DB if it exists
    if target_db.exists():
        safety_dir = DEFAULT_BACKUP_DIR
        safety_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safety_file = safety_dir / f"pre_restore_safety_{timestamp}.db"
        print(f"[*] Creating pre-restore safety snapshot: {safety_file.name}")
        try:
            source_conn = sqlite3.connect(str(target_db))
            dest_conn = sqlite3.connect(str(safety_file))
            with dest_conn:
                source_conn.backup(dest_conn)
            dest_conn.close()
            source_conn.close()
            print("[+] Safety snapshot created successfully.")
        except Exception as e:
            print(f"[!] Could not create safety snapshot: {e}", file=sys.stderr)
            print("[!] Aborting restore to avoid potential data loss.")
            return False

    # 4. Remove active WAL and SHM journal files
    wal_file = target_db.with_name(f"{target_db.name}-wal")
    shm_file = target_db.with_name(f"{target_db.name}-shm")
    if wal_file.exists():
        wal_file.unlink(missing_ok=True)
    if shm_file.exists():
        shm_file.unlink(missing_ok=True)

    # 5. Copy backup file to target DB
    print("[*] Copying backup to live database path...")
    shutil.copy2(backup_file, target_db)

    # 6. Verify restored database
    print("[*] Verifying restored live database...")
    if not verify_sqlite_file(target_db):
        print("[!] Restored database failed integrity check!", file=sys.stderr)
        return False

    # Report stats
    conn = sqlite3.connect(str(target_db))
    cur = conn.cursor()
    cur.execute("SELECT count(*) FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';")
    table_count = cur.fetchone()[0]
    conn.close()

    print("=" * 64)
    print(f"[+] Restore successfully completed! ({table_count} tables restored)")
    print(f"[+] Active database: {target_db.resolve()}")
    print("=" * 64)
    return True


def main():
    parser = argparse.ArgumentParser(description="NETWATER SQLite Database Restore Utility")
    parser.add_argument(
        "file",
        nargs="?",
        type=Path,
        help="Path to the backup .db file to restore"
    )
    parser.add_argument(
        "--latest",
        action="store_true",
        help="Automatically select and restore the latest backup in backups/"
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=DB_FILE,
        help="Path to target live database (default: netwater.db in root)"
    )
    parser.add_argument(
        "-f", "--force",
        action="store_true",
        help="Bypass interactive confirmation prompt"
    )
    args = parser.parse_args()

    if args.latest:
        backup_path = get_latest_backup(DEFAULT_BACKUP_DIR)
        if not backup_path:
            print(f"[!] No backups found in {DEFAULT_BACKUP_DIR}", file=sys.stderr)
            sys.exit(1)
    elif args.file:
        backup_path = args.file
    else:
        parser.print_help()
        sys.exit(1)

    success = perform_restore(backup_path, args.db, force=args.force)
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
