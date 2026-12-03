import pytest
import os
import sys
from pathlib import Path

# Add project root to sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.database import Base, engine, SessionLocal
from backend.app.services.security import ensure_canonical_roles_and_users, create_access_token

@pytest.fixture(scope="session", autouse=True)
def setup_test_db():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        ensure_canonical_roles_and_users(db)
    finally:
        db.close()
    yield

@pytest.fixture
def client():
    with TestClient(app) as test_client:
        token = create_access_token(1, "admin", "admin", ["*"])
        test_client.headers["Authorization"] = f"Bearer {token}"
        yield test_client

@pytest.fixture
def unauthenticated_client():
    with TestClient(app) as test_client:
        yield test_client

