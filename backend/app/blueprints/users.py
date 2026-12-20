"""User management blueprint (Admin CRUD + authenticated custodian directory)."""

from __future__ import annotations

from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required
from sqlalchemy import or_, select

from app.audit import record_access_log
from app.errors import APIError
from app.extensions import get_db
from app.models import User, UserRole
from app.schemas import CreateUserRequest, UpdateUserRoleRequest, UpdateUserStatusRequest
from app.security.passwords import hash_password
from app.security.rbac import get_current_user, roles_required

users_bp = Blueprint("users", __name__, url_prefix="/api/v1/users")


def _serialize_user_admin(user: User) -> dict[str, object]:
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "full_name": user.full_name,
        "badge_or_dept_id": user.badge_or_dept_id,
        "role": user.role.value,
        "wallet_address": user.wallet_address,
        "is_active": user.is_active,
        "failed_login_attempts": user.failed_login_attempts,
        "locked_until": user.locked_until.isoformat() if user.locked_until else None,
        "created_at": user.created_at.isoformat(),
    }


@users_bp.get("/custodians")
@jwt_required()
def list_custodians():
    """List active transfer-eligible custodians for transfer recipient selection."""
    current = get_current_user()
    db = get_db()
    eligible_roles = (
        UserRole.POLICE,
        UserRole.INVESTIGATOR,
        UserRole.FORENSIC,
        UserRole.COURT,
    )
    users = db.scalars(
        select(User)
        .where(User.is_active.is_(True), User.role.in_(eligible_roles), User.id != current.id)
        .order_by(User.role, User.full_name)
    ).all()
    return (
        jsonify(
            {
                "custodians": [
                    {
                        "id": u.id,
                        "username": u.username,
                        "full_name": u.full_name,
                        "badge_or_dept_id": u.badge_or_dept_id,
                        "role": u.role.value,
                        "wallet_address": u.wallet_address,
                    }
                    for u in users
                ]
            }
        ),
        200,
    )


@users_bp.get("")
@roles_required(UserRole.ADMIN)
def list_users():
    """List all users (Admin only)."""
    db = get_db()
    users = db.scalars(select(User).order_by(User.created_at.asc())).all()
    return jsonify({"users": [_serialize_user_admin(u) for u in users]}), 200


@users_bp.post("")
@roles_required(UserRole.ADMIN)
def create_user():
    """Create a new user account (Admin only)."""
    admin = get_current_user()
    payload = CreateUserRequest.model_validate(request.get_json(silent=True) or {})
    db = get_db()

    existing = db.scalar(
        select(User).where(
            or_(
                User.username == payload.username,
                User.email == payload.email,
                *(
                    [User.wallet_address == payload.wallet_address]
                    if payload.wallet_address
                    else []
                ),
            )
        )
    )
    if existing is not None:
        raise APIError(409, "USER_EXISTS", "Username, email, or wallet address already registered.")

    user = User(
        username=payload.username,
        email=payload.email,
        full_name=payload.full_name,
        badge_or_dept_id=payload.badge_or_dept_id,
        role=payload.role,
        wallet_address=payload.wallet_address,
        password_hash=hash_password(payload.password),
        is_active=True,
    )
    db.add(user)
    db.flush()
    record_access_log(
        db,
        action="USER_CREATE",
        user_id=admin.id,
        status_code=201,
        details={"target_user_id": user.id, "role": user.role.value},
    )
    db.commit()
    return jsonify({"user": _serialize_user_admin(user)}), 201


@users_bp.patch("/<user_id>/role")
@roles_required(UserRole.ADMIN)
def update_user_role(user_id: str):
    """Update a user's RBAC role (Admin only)."""
    admin = get_current_user()
    payload = UpdateUserRoleRequest.model_validate(request.get_json(silent=True) or {})
    db = get_db()
    user = db.get(User, user_id)
    if user is None:
        raise APIError(404, "USER_NOT_FOUND", "User not found.")

    old_role = user.role.value
    user.role = payload.role
    record_access_log(
        db,
        action="USER_ROLE_UPDATE",
        user_id=admin.id,
        status_code=200,
        details={"target_user_id": user.id, "old_role": old_role, "new_role": user.role.value},
    )
    db.commit()
    return jsonify({"user": _serialize_user_admin(user)}), 200


@users_bp.patch("/<user_id>/status")
@roles_required(UserRole.ADMIN)
def update_user_status(user_id: str):
    """Activate, deactivate, or unlock a user account (Admin only)."""
    admin = get_current_user()
    payload = UpdateUserStatusRequest.model_validate(request.get_json(silent=True) or {})
    db = get_db()
    user = db.get(User, user_id)
    if user is None:
        raise APIError(404, "USER_NOT_FOUND", "User not found.")
    if user.id == admin.id and not payload.is_active:
        raise APIError(400, "INVALID_OPERATION", "Administrators cannot deactivate themselves.")

    user.is_active = payload.is_active
    if payload.unlock_account:
        user.failed_login_attempts = 0
        user.locked_until = None
    record_access_log(
        db,
        action="USER_STATUS_UPDATE",
        user_id=admin.id,
        status_code=200,
        details={"target_user_id": user.id, "is_active": user.is_active},
    )
    db.commit()
    return jsonify({"user": _serialize_user_admin(user)}), 200
