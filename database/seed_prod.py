#!/usr/bin/env python3
"""
NETWATER Production Baseline Data Seeder
Seeds essential core roles, default permissions, and system configurations.
"""
import sys
import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.database import SessionLocal, Base, engine
from backend.app.models.user import Role, User
from backend.app.models.audit import AuditLog

def seed_production_baseline():
    """Seeds foundational roles and system admin user required for production."""
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        # 1. System Roles
        roles_data = [
            {
                "name": "admin",
                "description": "Full system administrator with unconstrained access",
                "permissions": json.dumps(["*"])
            },
            {
                "name": "operator",
                "description": "SCADA telemetry monitoring, valve actuation, and alarm acknowledgment",
                "permissions": json.dumps(["scada:read", "scada:control", "alarms:ack", "reports:read"])
            },
            {
                "name": "technician",
                "description": "Field instrument calibration, meter maintenance, and network repairs",
                "permissions": json.dumps(["meters:write", "network:write", "scada:read"])
            },
            {
                "name": "subscriber",
                "description": "Resident customer viewing apartment water consumption and billing",
                "permissions": json.dumps(["meters:view_own", "bills:view_own"])
            },
            {
                "name": "auditor",
                "description": "Read-only access to audit logs, water loss analytics, and compliance reports",
                "permissions": json.dumps(["audit:read", "reports:read", "scada:read"])
            }
        ]

        for r_info in roles_data:
            existing = db.query(Role).filter(Role.name == r_info["name"]).first()
            if not existing:
                role = Role(
                    name=r_info["name"],
                    description=r_info["description"],
                    permissions=r_info["permissions"]
                )
                db.add(role)
        db.commit()

        # 2. System Root Admin
        admin_role = db.query(Role).filter(Role.name == "admin").first()
        admin_user = db.query(User).filter(User.username == "admin").first()
        if not admin_user:
            admin_user = User(
                username="admin",
                email="admin@netwater.local",
                hashed_password="pbkdf2:sha256:260000$default_admin_hash",  # In real deploy, hashed with passlib/bcrypt
                full_name="NETWATER System Administrator",
                phone_number="+998712000001",
                is_active=True,
                is_superuser=True,
                role_id=admin_role.id
            )
            db.add(admin_user)
            db.commit()

        db.add(AuditLog(
            action="PRODUCTION_SEED_COMPLETED",
            operator="SYSTEM",
            entity_type="SYSTEM",
            details="Production baseline roles and root administrator verified."
        ))
        db.commit()
        print("✓ Production baseline data successfully seeded.")
    finally:
        db.close()

if __name__ == "__main__":
    seed_production_baseline()
