#!/usr/bin/env python3
"""
NETWATER Database Initialization and Migration Tool
Supports:
- Schema generation with SQLAlchemy ORM and Alembic migrations
- Production baseline seeding (roles, admin)
- Separate development sample data seeding
"""
import sys
import argparse
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.config import settings
from backend.app.database import engine, Base
import backend.app.models
from database.seed_prod import seed_production_baseline
from database.seed_dev import seed_development_sample_data

def init_database(reset: bool = False, seed_dev: bool = False):
    print("=" * 60)
    print(f"   NETWATER Database Manager")
    print(f"   Target: {settings.DATABASE_URL}")
    print("=" * 60)

    if reset:
        print("⚠ Dropping existing database tables...")
        Base.metadata.drop_all(bind=engine)
        print("Tables dropped.")

    print("Creating all tables according to SQLAlchemy ORM metadata...")
    Base.metadata.create_all(bind=engine)
    print("✓ Tables successfully created.")

    print("Seeding production baseline data...")
    seed_production_baseline()

    if seed_dev:
        print("Seeding development sample data...")
        seed_development_sample_data()

    print("✓ Database initialization complete.")

def main():
    parser = argparse.ArgumentParser(description="NETWATER Database Management CLI")
    parser.add_argument("--reset", action="store_true", help="Drop and recreate all tables")
    parser.add_argument("--dev", action="store_true", help="Seed sample development data")
    args = parser.parse_args()

    init_database(reset=args.reset, seed_dev=args.dev)

if __name__ == "__main__":
    main()
