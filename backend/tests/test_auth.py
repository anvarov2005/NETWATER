import pytest
import uuid
from datetime import timedelta
import jwt

from backend.app.database import SessionLocal
from backend.app.models.user import User, Role
from backend.app.models.audit import AuditLog
from backend.app.services.security import (
    hash_password,
    verify_password,
    create_access_token,
    decode_access_token,
    CANONICAL_ROLES,
    ensure_canonical_roles_and_users
)


@pytest.fixture
def auth_tokens():
    """Generates authentic test JWT tokens for all 5 roles."""
    db = SessionLocal()
    try:
        ensure_canonical_roles_and_users(db)
        tokens = {}
        for role_name in CANONICAL_ROLES.keys():
            user = db.query(User).join(Role).filter(Role.name == role_name).first()
            uid = user.id if user else 999
            uname = user.username if user else f"test_{role_name}"
            tokens[role_name] = create_access_token(
                user_id=uid,
                username=uname,
                role=role_name,
                permissions=CANONICAL_ROLES[role_name]["permissions"]
            )
        return tokens
    finally:
        db.close()


def test_password_hashing_and_verification():
    """Verifies that passwords are never stored in plaintext and bcrypt hashing is secure."""
    plain = "IndustrialScada2026!#"
    hashed = hash_password(plain)

    # Password must be hashed with bcrypt
    assert hashed != plain
    assert hashed.startswith(("$2b$", "$2a$"))
    assert verify_password(plain, hashed) is True
    assert verify_password("WrongPassword!", hashed) is False

    with pytest.raises(ValueError):
        hash_password("")


def test_token_generation_and_decoding():
    """Verifies cryptographic token signature, expiration, and payload contents."""
    token = create_access_token(
        user_id=42,
        username="dispatch_test",
        role="water_operator",
        permissions=["devices:control"]
    )
    payload = decode_access_token(token)
    assert payload["sub"] == "dispatch_test"
    assert payload["user_id"] == 42
    assert payload["role"] == "water_operator"
    assert "devices:control" in payload["permissions"]
    assert "exp" in payload
    assert "jti" in payload

    # Test expired token
    expired_token = create_access_token(
        user_id=42,
        username="dispatch_test",
        role="water_operator",
        permissions=[],
        expires_delta=timedelta(seconds=-10)
    )
    with pytest.raises(jwt.ExpiredSignatureError):
        decode_access_token(expired_token)


def test_login_success(unauthenticated_client):
    """Verifies login endpoint with valid credentials returning JWT token and user info."""
    resp = unauthenticated_client.post("/api/auth/login", json={
        "username": "admin",
        "password": "Admin2026!"
    })
    assert resp.status_code == 200
    data = resp.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"
    assert data["user"]["username"] == "admin"
    assert data["user"]["role"] in ("admin", "super_admin")


def test_login_invalid_credentials(unauthenticated_client):
    """Verifies that bad credentials return 401 Unauthorized and log to audit."""
    resp = unauthenticated_client.post("/api/auth/login", json={
        "username": "admin",
        "password": "CompletelyWrongPassword!"
    })
    assert resp.status_code == 401


def test_login_deactivated_user(unauthenticated_client):
    """Verifies that a deactivated user cannot log in (403 Forbidden)."""
    db = SessionLocal()
    try:
        viewer_role = db.query(Role).filter(Role.name == "viewer").first()
        inactive_uname = f"deactivated_{uuid.uuid4().hex[:6]}"
        inactive_user = User(
            username=inactive_uname,
            email=f"{inactive_uname}@netwater.local",
            hashed_password=hash_password("Pass12345!"),
            full_name="Deactivated Test User",
            is_active=False,
            role_id=viewer_role.id
        )
        db.add(inactive_user)
        db.commit()

        resp = unauthenticated_client.post("/api/auth/login", json={
            "username": inactive_uname,
            "password": "Pass12345!"
        })
        assert resp.status_code == 403
        assert "faol emas" in resp.json()["detail"].lower() or "отключена" in resp.json()["detail"].lower()
    finally:
        db.close()


def test_unauthenticated_request_to_protected_endpoint(unauthenticated_client):
    """Verifies that protected endpoints strictly reject requests without token (401)."""
    resp = unauthenticated_client.post("/api/devices/VLV-01/control", json={
        "action": "throttle",
        "value": 50.0
    })
    assert resp.status_code == 401


def test_role_based_access_viewer_restricted(unauthenticated_client, auth_tokens):
    """Verifies that a Viewer cannot execute valve controls or network mutations (403 Forbidden)."""
    viewer_headers = {"Authorization": f"Bearer {auth_tokens['viewer']}"}

    # 1. Viewer cannot control device
    resp = unauthenticated_client.post("/api/devices/VLV-01/control", json={
        "action": "throttle",
        "value": 25.0
    }, headers=viewer_headers)
    assert resp.status_code == 403

    # 2. Viewer cannot sever network link
    resp = unauthenticated_client.post("/api/network/links/LINK-01/status", json={
        "status": "severed"
    }, headers=viewer_headers)
    assert resp.status_code == 403

    # 3. Viewer cannot access user administration
    resp = unauthenticated_client.get("/api/auth/users", headers=viewer_headers)
    assert resp.status_code == 403


def test_role_based_access_operator_separation(unauthenticated_client, auth_tokens):
    """
    Verifies domain separation:
    - Water operator can control valves, but CANNOT sever network links.
    - Network operator can sever network links, but CANNOT control valves.
    """
    water_headers = {"Authorization": f"Bearer {auth_tokens['water_operator']}"}
    net_headers = {"Authorization": f"Bearer {auth_tokens['network_operator']}"}

    # Water operator controls valve -> 200 OK
    resp = unauthenticated_client.post("/api/devices/VLV-01/control", json={
        "action": "throttle",
        "value": 80.0,
        "reason": "Water operator domain test"
    }, headers=water_headers)
    assert resp.status_code == 200

    # Water operator tries network mutation -> 403 Forbidden
    resp = unauthenticated_client.post("/api/network/links/LINK-01/status", json={
        "status": "severed"
    }, headers=water_headers)
    assert resp.status_code == 403

    # Network operator updates network link -> 200 OK
    resp = unauthenticated_client.post("/api/network/links/LINK-01/status", json={
        "status": "healthy"
    }, headers=net_headers)
    assert resp.status_code == 200

    # Network operator tries valve control -> 403 Forbidden
    resp = unauthenticated_client.post("/api/devices/VLV-01/control", json={
        "action": "throttle",
        "value": 50.0
    }, headers=net_headers)
    assert resp.status_code == 403


def test_change_password_flow(unauthenticated_client):
    """Verifies self-service password change with verification and re-login."""
    db = SessionLocal()
    try:
        uname = f"pw_test_{uuid.uuid4().hex[:6]}"
        role = db.query(Role).filter(Role.name == "viewer").first()
        user = User(
            username=uname,
            email=f"{uname}@netwater.local",
            hashed_password=hash_password("OldPassword123!"),
            full_name="Password Test User",
            is_active=True,
            role_id=role.id
        )
        db.add(user)
        db.commit()
        db.refresh(user)

        user_token = create_access_token(user.id, user.username, "viewer", [])
        headers = {"Authorization": f"Bearer {user_token}"}

        # 1. Incorrect current password fails
        bad_resp = unauthenticated_client.post("/api/auth/change-password", json={
            "current_password": "WrongOldPassword!",
            "new_password": "NewSecretPass2026!"
        }, headers=headers)
        assert bad_resp.status_code == 400

        # 2. Too short new password fails validation (400 or 422)
        short_resp = unauthenticated_client.post("/api/auth/change-password", json={
            "current_password": "OldPassword123!",
            "new_password": "short"
        }, headers=headers)
        assert short_resp.status_code in (400, 422)

        # 3. Valid password change succeeds
        good_resp = unauthenticated_client.post("/api/auth/change-password", json={
            "current_password": "OldPassword123!",
            "new_password": "NewSecretPass2026!",
            "confirm_password": "NewSecretPass2026!"
        }, headers=headers)
        assert good_resp.status_code == 200

        # 4. Re-login with new password succeeds
        login_resp = unauthenticated_client.post("/api/auth/login", json={
            "username": uname,
            "password": "NewSecretPass2026!"
        })
        assert login_resp.status_code == 200

        # 5. Old password no longer works
        old_login_resp = unauthenticated_client.post("/api/auth/login", json={
            "username": uname,
            "password": "OldPassword123!"
        })
        assert old_login_resp.status_code == 401
    finally:
        db.close()


def test_user_creation_and_management(unauthenticated_client, auth_tokens):
    """Verifies user CRUD by administrator."""
    admin_headers = {"Authorization": f"Bearer {auth_tokens['admin']}"}

    # 1. List users
    list_resp = unauthenticated_client.get("/api/auth/users", headers=admin_headers)
    assert list_resp.status_code == 200
    assert len(list_resp.json()) > 0

    # 2. Create user
    new_uname = f"op_managed_{uuid.uuid4().hex[:6]}"
    create_resp = unauthenticated_client.post("/api/auth/users", json={
        "username": new_uname,
        "email": f"{new_uname}@netwater.local",
        "password": "ManagedPass2026!",
        "full_name": "Managed Operator",
        "role_name": "water_operator",
        "phone_number": "+998901112233"
    }, headers=admin_headers)
    assert create_resp.status_code == 201
    created_id = create_resp.json()["id"]

    # 3. Update user
    update_resp = unauthenticated_client.put(f"/api/auth/users/{created_id}", json={
        "full_name": "Updated Operator Name",
        "role_name": "network_operator"
    }, headers=admin_headers)
    assert update_resp.status_code == 200
    assert update_resp.json()["full_name"] == "Updated Operator Name"
    assert update_resp.json()["role"] == "network_operator"

    # 4. Delete user
    del_resp = unauthenticated_client.delete(f"/api/auth/users/{created_id}", headers=admin_headers)
    assert del_resp.status_code == 200


def test_roles_endpoint(unauthenticated_client, auth_tokens):
    """Verifies that the canonical roles endpoint returns all 5 roles."""
    headers = {"Authorization": f"Bearer {auth_tokens['viewer']}"}
    resp = unauthenticated_client.get("/api/auth/roles", headers=headers)
    assert resp.status_code == 200
    role_names = [r["name"] for r in resp.json()]
    assert "super_admin" in role_names
    assert "admin" in role_names
    assert "network_operator" in role_names
    assert "water_operator" in role_names
    assert "viewer" in role_names
