import json
import logging
from typing import Optional, List, Dict, Any
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status, Header, Query, Request
from fastapi.security import OAuth2PasswordBearer
from pydantic import BaseModel, Field, EmailStr
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
import jwt

from backend.app.database import get_db
from backend.app.models.user import User, Role
from backend.app.models.audit import AuditLog
from backend.app.services.security import (
    hash_password,
    verify_password,
    create_access_token,
    decode_access_token,
    record_audit_log,
    ensure_canonical_roles_and_users,
    CANONICAL_ROLES
)

logger = logging.getLogger("netwater.auth")
router = APIRouter(prefix="/api/auth", tags=["Authentication & RBAC"])

# OAuth2 scheme for standard Bearer header
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)


# -------------------------------------------------------------
# Pydantic Request / Response Schemas
# -------------------------------------------------------------
class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=50, description="Username or email")
    password: str = Field(..., min_length=1, max_length=128, description="Plaintext password")

class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, description="Current user password")
    new_password: str = Field(..., min_length=8, max_length=128, description="New password (min 8 chars)")
    confirm_password: Optional[str] = None

class UserCreateRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    email: str = Field(..., min_length=5, max_length=100)
    password: str = Field(..., min_length=8, max_length=128)
    full_name: str = Field(..., min_length=2, max_length=100)
    role_name: str = Field(..., description="Role: super_admin, admin, network_operator, water_operator, viewer")
    phone_number: Optional[str] = None
    is_active: bool = True

class UserUpdateRequest(BaseModel):
    full_name: Optional[str] = None
    email: Optional[str] = None
    role_name: Optional[str] = None
    phone_number: Optional[str] = None
    is_active: Optional[bool] = None

class UserStatusRequest(BaseModel):
    is_active: bool


# -------------------------------------------------------------
# Authentication & Authorization Dependencies
# -------------------------------------------------------------
def get_current_user(
    token: Optional[str] = Depends(oauth2_scheme),
    auth_header: Optional[str] = Header(None, alias="Authorization"),
    db: Session = Depends(get_db)
) -> User:
    """
    Extracts and validates the JWT Bearer token from Authorization header.
    Returns the authenticated User model.
    """
    ensure_canonical_roles_and_users(db)

    raw_token = token
    if not raw_token and auth_header and auth_header.startswith("Bearer "):
        raw_token = auth_header.split(" ", 1)[1].strip()

    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided. Expected 'Authorization: Bearer <token>'",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = decode_access_token(raw_token)
        username = payload.get("sub")
        user_id = payload.get("user_id")
        if not username:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token payload: missing subject identifier",
                headers={"WWW-Authenticate": "Bearer"},
            )
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session token has expired. Please log in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except (jwt.InvalidTokenError, Exception) as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Malformed or invalid authentication token: {str(e)}",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = None
    if user_id:
        user = db.query(User).filter(User.id == user_id).first()
    if not user and username:
        user = db.query(User).filter(User.username == username).first()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account associated with this token no longer exists.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated. Please contact your system administrator.",
        )

    return user


def require_roles(allowed_roles: List[str]):
    """
    Role-Based Access Control dependency factory.
    Verifies that the current user has one of the allowed roles,
    or has super_admin / is_superuser privileges.
    """
    def role_checker(
        request: Request,
        current_user: User = Depends(get_current_user),
        db: Session = Depends(get_db)
    ) -> User:
        user_role = current_user.role.name if current_user.role else "viewer"
        is_allowed = (
            user_role in allowed_roles or
            user_role == "super_admin" or
            current_user.is_superuser
        )

        if not is_allowed:
            client_ip = request.client.host if request.client else "127.0.0.1"
            record_audit_log(
                db=db,
                action="UNAUTHORIZED_ACCESS_DENIED",
                operator=current_user.username,
                status="denied",
                details=f"User role '{user_role}' denied access to {request.method} {request.url.path}. Required: {allowed_roles}",
                entity_type="rbac",
                ip_address=client_ip,
                user_id=current_user.id
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Forbidden: role '{user_role}' lacks permissions for this action. Required: {', '.join(allowed_roles)}"
            )

        return current_user

    return role_checker


# -------------------------------------------------------------
# Endpoints: Login, Logout, Me, Password Change
# -------------------------------------------------------------
@router.post("/login")
def login(login_data: LoginRequest, request: Request, db: Session = Depends(get_db)):
    """
    Validates user credentials, records audit trails, and returns a signed JWT Bearer token.
    """
    ensure_canonical_roles_and_users(db)

    username_clean = login_data.username.strip()
    client_ip = request.client.host if request.client else "127.0.0.1"

    # Find user by username or email
    user = db.query(User).filter(
        (User.username == username_clean) | (User.email == username_clean)
    ).first()

    if not user or not verify_password(login_data.password, user.hashed_password):
        record_audit_log(
            db=db,
            action="LOGIN_FAILED",
            operator=username_clean,
            status="failed",
            details="Invalid username or password supplied",
            ip_address=client_ip
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Noto'g'ri foydalanuvchi nomi yoki parol (Неверное имя пользователя или пароль)."
        )

    if not user.is_active:
        record_audit_log(
            db=db,
            action="LOGIN_BLOCKED",
            operator=user.username,
            status="blocked",
            details="Login blocked: user account is deactivated",
            ip_address=client_ip,
            user_id=user.id
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Hisob faol emas. Administratorga murojaat qiling (Учетная запись отключена)."
        )

    # Resolve role and permissions
    role_name = user.role.name if user.role else "viewer"
    role_info = CANONICAL_ROLES.get(role_name, {
        "title": role_name.capitalize(),
        "permissions": []
    })

    permissions = []
    if user.role and user.role.permissions:
        try:
            permissions = json.loads(user.role.permissions)
        except Exception:
            permissions = role_info.get("permissions", [])
    else:
        permissions = role_info.get("permissions", [])

    token = create_access_token(
        user_id=user.id,
        username=user.username,
        role=role_name,
        permissions=permissions
    )

    record_audit_log(
        db=db,
        action="LOGIN_SUCCESS",
        operator=user.username,
        status="success",
        details=f"Successful authentication under role '{role_name}'",
        ip_address=client_ip,
        user_id=user.id
    )

    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in": 86400,
        "user": {
            "id": user.id,
            "username": user.username,
            "full_name": user.full_name,
            "email": user.email,
            "phone_number": user.phone_number,
            "role": role_name,
            "role_title": role_info.get("title", role_name),
            "permissions": permissions,
            "is_superuser": user.is_superuser
        }
    }


@router.post("/logout")
def logout(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Logs out the user and records an audit log event.
    """
    client_ip = request.client.host if request.client else "127.0.0.1"
    record_audit_log(
        db=db,
        action="LOGOUT",
        operator=current_user.username,
        status="success",
        details="User successfully logged out of session",
        ip_address=client_ip,
        user_id=current_user.id
    )
    return {"success": True, "message": "Muvaffaqiyatli chiqildi (Успешный выход)."}


@router.get("/me")
def get_current_user_profile(current_user: User = Depends(get_current_user)):
    """
    Returns the authenticated user profile, assigned role, and permissions.
    """
    role_name = current_user.role.name if current_user.role else "viewer"
    role_info = CANONICAL_ROLES.get(role_name, {"title": role_name.capitalize(), "permissions": []})

    permissions = []
    if current_user.role and current_user.role.permissions:
        try:
            permissions = json.loads(current_user.role.permissions)
        except Exception:
            permissions = role_info.get("permissions", [])
    else:
        permissions = role_info.get("permissions", [])

    return {
        "id": current_user.id,
        "username": current_user.username,
        "full_name": current_user.full_name,
        "email": current_user.email,
        "phone_number": current_user.phone_number,
        "role": role_name,
        "role_title": role_info.get("title", role_name),
        "permissions": permissions,
        "is_active": current_user.is_active,
        "is_superuser": current_user.is_superuser
    }


@router.post("/change-password")
def change_password(
    data: ChangePasswordRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Secure password update with verification of current password and bcrypt re-hashing.
    """
    client_ip = request.client.host if request.client else "127.0.0.1"

    if not verify_password(data.current_password, current_user.hashed_password):
        record_audit_log(
            db=db,
            action="PASSWORD_CHANGE_FAILED",
            operator=current_user.username,
            status="failed",
            details="Incorrect current password provided",
            ip_address=client_ip,
            user_id=current_user.id
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Joriy parol noto'g'ri (Неверный текущий пароль)."
        )

    if data.confirm_password and data.new_password != data.confirm_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Yangi parollar mos kelmadi (Новые пароли не совпадают)."
        )

    if len(data.new_password) < 8:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Yangi parol kamida 8 ta belgidan iborat bo'lishi kerak (Минимум 8 символов)."
        )

    current_user.hashed_password = hash_password(data.new_password)
    current_user.updated_at = datetime.now(timezone.utc)
    db.commit()

    record_audit_log(
        db=db,
        action="PASSWORD_CHANGED",
        operator=current_user.username,
        status="success",
        details="User password updated securely",
        ip_address=client_ip,
        user_id=current_user.id
    )

    return {"success": True, "message": "Parol muvaffaqiyatli o'zgartirildi (Пароль успешно изменен)."}


# -------------------------------------------------------------
# User Management & RBAC Administration (Admin & Super Admin)
# -------------------------------------------------------------
@router.get("/roles")
def list_available_roles(current_user: User = Depends(get_current_user)):
    """
    Lists the 5 canonical roles and their descriptions.
    """
    result = []
    for r_name, r_info in CANONICAL_ROLES.items():
        result.append({
            "name": r_name,
            "title": r_info["title"],
            "description": r_info["description"],
            "permissions": r_info["permissions"]
        })
    return result


@router.get("/users")
def list_users(
    current_user: User = Depends(require_roles(["super_admin", "admin"])),
    db: Session = Depends(get_db)
):
    """
    Lists all system users with their roles and status.
    Protected: Super Admin and Admin only.
    """
    users = db.query(User).order_by(User.id.asc()).all()
    out = []
    for u in users:
        role_name = u.role.name if u.role else "viewer"
        role_info = CANONICAL_ROLES.get(role_name, {"title": role_name.capitalize()})
        out.append({
            "id": u.id,
            "username": u.username,
            "email": u.email,
            "full_name": u.full_name,
            "phone_number": u.phone_number,
            "role": role_name,
            "role_title": role_info.get("title", role_name),
            "is_active": u.is_active,
            "is_superuser": u.is_superuser,
            "created_at": u.created_at.isoformat() if u.created_at else None
        })
    return out


@router.post("/users", status_code=status.HTTP_201_CREATED)
def create_user(
    data: UserCreateRequest,
    request: Request,
    current_user: User = Depends(require_roles(["super_admin", "admin"])),
    db: Session = Depends(get_db)
):
    """
    Creates a new user with hashed password and assigned role.
    Admin cannot create super_admin accounts (only super_admin can).
    """
    client_ip = request.client.host if request.client else "127.0.0.1"

    if data.role_name not in CANONICAL_ROLES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Mavjud bo'lmagan rol: {data.role_name}. Ruxsat etilganlar: {list(CANONICAL_ROLES.keys())}"
        )

    # Enforce hierarchy: only super_admin can create super_admin
    if data.role_name == "super_admin" and current_user.role.name != "super_admin" and not current_user.is_superuser:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Faqat Super Administrator 'super_admin' rolini yarata oladi."
        )

    # Check username / email uniqueness
    existing_u = db.query(User).filter(User.username == data.username).first()
    if existing_u:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Foydalanuvchi nomi band: '{data.username}'."
        )

    existing_e = db.query(User).filter(User.email == data.email).first()
    if existing_e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Email manzil ro'yxatdan o'tgan: '{data.email}'."
        )

    role = db.query(Role).filter(Role.name == data.role_name).first()
    if not role:
        ensure_canonical_roles_and_users(db)
        role = db.query(Role).filter(Role.name == data.role_name).first()

    new_user = User(
        username=data.username,
        email=data.email,
        hashed_password=hash_password(data.password),
        full_name=data.full_name,
        phone_number=data.phone_number,
        is_active=data.is_active,
        is_superuser=(data.role_name == "super_admin"),
        role_id=role.id
    )

    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    record_audit_log(
        db=db,
        action="USER_CREATED",
        operator=current_user.username,
        status="success",
        details=f"Created user '{new_user.username}' with role '{data.role_name}'",
        entity_type="user",
        entity_id=str(new_user.id),
        ip_address=client_ip,
        user_id=current_user.id
    )

    role_info = CANONICAL_ROLES.get(data.role_name, {})
    return {
        "id": new_user.id,
        "username": new_user.username,
        "email": new_user.email,
        "full_name": new_user.full_name,
        "phone_number": new_user.phone_number,
        "role": data.role_name,
        "role_title": role_info.get("title", data.role_name),
        "is_active": new_user.is_active,
        "is_superuser": new_user.is_superuser
    }


@router.put("/users/{user_id}")
def update_user(
    user_id: int,
    data: UserUpdateRequest,
    request: Request,
    current_user: User = Depends(require_roles(["super_admin", "admin"])),
    db: Session = Depends(get_db)
):
    """
    Updates user details, assigned role, or active status.
    """
    client_ip = request.client.host if request.client else "127.0.0.1"
    target_user = db.query(User).filter(User.id == user_id).first()

    if not target_user:
        raise HTTPException(status_code=404, detail="Foydalanuvchi topilmadi.")

    # Hierarchy guard
    if target_user.role.name == "super_admin" and current_user.role.name != "super_admin" and not current_user.is_superuser:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Super Administrator hisobini faqat Super Administrator o'zgartira oladi."
        )

    if data.role_name:
        if data.role_name not in CANONICAL_ROLES:
            raise HTTPException(status_code=400, detail="Mavjud bo'lmagan rol.")
        if data.role_name == "super_admin" and current_user.role.name != "super_admin" and not current_user.is_superuser:
            raise HTTPException(status_code=403, detail="Ruxsat etilmagan rol tayinlash.")
        
        role = db.query(Role).filter(Role.name == data.role_name).first()
        target_user.role_id = role.id
        target_user.is_superuser = (data.role_name == "super_admin")

    if data.full_name is not None:
        target_user.full_name = data.full_name
    if data.email is not None:
        target_user.email = data.email
    if data.phone_number is not None:
        target_user.phone_number = data.phone_number
    if data.is_active is not None:
        target_user.is_active = data.is_active

    target_user.updated_at = datetime.now(timezone.utc)
    db.commit()

    record_audit_log(
        db=db,
        action="USER_UPDATED",
        operator=current_user.username,
        status="success",
        details=f"Updated user ID {user_id} ({target_user.username})",
        entity_type="user",
        entity_id=str(user_id),
        ip_address=client_ip,
        user_id=current_user.id
    )

    role_name = target_user.role.name if target_user.role else "viewer"
    return {
        "id": target_user.id,
        "username": target_user.username,
        "email": target_user.email,
        "full_name": target_user.full_name,
        "phone_number": target_user.phone_number,
        "role": role_name,
        "is_active": target_user.is_active,
        "is_superuser": target_user.is_superuser
    }


@router.delete("/users/{user_id}")
def delete_user(
    user_id: int,
    request: Request,
    current_user: User = Depends(require_roles(["super_admin", "admin"])),
    db: Session = Depends(get_db)
):
    """
    Deletes or deactivates a user. Prevents self-deletion or deletion of root superadmin.
    """
    client_ip = request.client.host if request.client else "127.0.0.1"

    if current_user.id == user_id:
        raise HTTPException(status_code=400, detail="O'z hisobingizni o'chira olmaysiz (Cannot delete yourself).")

    target_user = db.query(User).filter(User.id == user_id).first()
    if not target_user:
        raise HTTPException(status_code=404, detail="Foydalanuvchi topilmadi.")

    if target_user.username in ("superadmin", "admin") and target_user.id == 1:
        raise HTTPException(status_code=400, detail="Bosh administrator hisobini o'chirib bo'lmaydi.")

    if target_user.role.name == "super_admin" and current_user.role.name != "super_admin" and not current_user.is_superuser:
        raise HTTPException(status_code=403, detail="Super Administrator hisobini o'chirish huquqi yo'q.")

    target_username = target_user.username
    try:
        db.delete(target_user)
        db.commit()
    except IntegrityError:
        # If relations exist (e.g. audit logs or subscriber link), soft-deactivate instead
        db.rollback()
        target_user = db.query(User).filter(User.id == user_id).first()
        target_user.is_active = False
        db.commit()

    record_audit_log(
        db=db,
        action="USER_DELETED",
        operator=current_user.username,
        status="success",
        details=f"User '{target_username}' (ID {user_id}) removed from active system",
        entity_type="user",
        entity_id=str(user_id),
        ip_address=client_ip,
        user_id=current_user.id
    )

    return {"success": True, "message": f"Foydalanuvchi '{target_username}' muvaffaqiyatli o'chirildi."}
