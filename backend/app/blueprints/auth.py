"""Authentication blueprint: login, JWT refresh rotation, logout, and profile."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import (
    create_access_token,
    create_refresh_token,
    decode_token,
    get_jwt,
    get_jwt_identity,
    jwt_required,
)
from sqlalchemy import or_, select

from app.audit import record_access_log
from app.errors import APIError
from app.extensions import get_db, limiter
from app.models import RefreshToken, User, utcnow
from app.schemas import LoginRequest
from app.security.passwords import verify_password
from app.security.rbac import get_current_user

auth_bp = Blueprint("auth", __name__, url_prefix="/api/v1/auth")
logger = logging.getLogger(__name__)


def _serialize_user(user: User) -> dict[str, object]:
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "full_name": user.full_name,
        "badge_or_dept_id": user.badge_or_dept_id,
        "role": user.role.value,
        "wallet_address": user.wallet_address,
        "is_active": user.is_active,
        "created_at": user.created_at.isoformat(),
    }


def _issue_token_pair(user: User) -> tuple[str, str]:
    claims = {"role": user.role.value, "username": user.username}
    access_token = create_access_token(identity=user.id, additional_claims=claims)
    refresh_token = create_refresh_token(identity=user.id, additional_claims=claims)
    decoded = decode_token(refresh_token)
    jti = decoded["jti"]
    exp_ts = decoded["exp"]
    expires_at = datetime.fromtimestamp(exp_ts, tz=UTC)

    db = get_db()
    db.add(RefreshToken(jti=jti, user_id=user.id, expires_at=expires_at))
    return access_token, refresh_token


@auth_bp.post("/login")
@limiter.limit("10 per minute")
def login():
    """Authenticate user with Argon2 password check, lockout protection, and JWT issuance."""
    payload = LoginRequest.model_validate(request.get_json(silent=True) or {})
    db = get_db()
    user = db.scalar(
        select(User).where(or_(User.username == payload.username, User.email == payload.username))
    )
    if user is None:
        record_access_log(
            db,
            action="LOGIN_FAILED",
            status_code=401,
            details={"username": payload.username, "reason": "unknown_user"},
        )
        db.commit()
        raise APIError(401, "INVALID_CREDENTIALS", "Invalid username or password.")

    if not user.is_active:
        raise APIError(403, "ACCOUNT_DISABLED", "Account is disabled. Contact an administrator.")

    now = utcnow()
    locked_until = user.locked_until
    if locked_until is not None:
        if locked_until.tzinfo is None:
            locked_until = locked_until.replace(tzinfo=UTC)
        if locked_until > now:
            raise APIError(
                423,
                "ACCOUNT_LOCKED",
                "Account temporarily locked due to repeated failed login attempts.",
                {"locked_until": locked_until.isoformat()},
            )

    if not verify_password(user.password_hash, payload.password):
        user.failed_login_attempts += 1
        max_attempts = int(current_app.config["MAX_FAILED_LOGINS"])
        lock_mins = int(current_app.config["LOCKOUT_MINUTES"])
        if user.failed_login_attempts >= max_attempts:
            user.locked_until = now + timedelta(minutes=lock_mins)
        record_access_log(
            db,
            action="LOGIN_FAILED",
            user_id=user.id,
            status_code=401,
            details={"attempts": user.failed_login_attempts},
        )
        db.commit()
        raise APIError(401, "INVALID_CREDENTIALS", "Invalid username or password.")

    user.failed_login_attempts = 0
    user.locked_until = None
    access_token, refresh_token = _issue_token_pair(user)
    record_access_log(db, action="LOGIN", user_id=user.id, status_code=200)
    db.commit()

    return (
        jsonify(
            {
                "access_token": access_token,
                "refresh_token": refresh_token,
                "token_type": "Bearer",
                "user": _serialize_user(user),
            }
        ),
        200,
    )


@auth_bp.post("/refresh")
@jwt_required(refresh=True)
def refresh():
    """Rotate refresh token, detect token reuse, and issue a fresh JWT pair."""
    jwt_data = get_jwt()
    jti = jwt_data["jti"]
    user_id = get_jwt_identity()
    db = get_db()

    stored = db.scalar(select(RefreshToken).where(RefreshToken.jti == jti))
    if stored is None or stored.revoked_at is not None:
        # Token reuse or unknown token: revoke all active tokens for this user
        active_tokens = db.scalars(
            select(RefreshToken).where(
                RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None)
            )
        ).all()
        now = utcnow()
        for tok in active_tokens:
            tok.revoked_at = now
        db.commit()
        raise APIError(401, "TOKEN_REVOKED", "Refresh token has been revoked or already used.")

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise APIError(401, "UNAUTHORIZED", "Account unavailable.")

    new_access, new_refresh = _issue_token_pair(user)
    new_jti = decode_token(new_refresh)["jti"]
    stored.revoked_at = utcnow()
    stored.replaced_by_jti = new_jti
    db.commit()

    return (
        jsonify(
            {
                "access_token": new_access,
                "refresh_token": new_refresh,
                "token_type": "Bearer",
            }
        ),
        200,
    )


@auth_bp.post("/logout")
@jwt_required(verify_type=False)
def logout():
    """Revoke current refresh token (and/or all active refresh tokens on logout)."""
    jwt_data = get_jwt()
    user_id = get_jwt_identity()
    db = get_db()
    now = utcnow()

    if jwt_data.get("type") == "refresh":
        tok = db.scalar(select(RefreshToken).where(RefreshToken.jti == jwt_data["jti"]))
        if tok is not None and tok.revoked_at is None:
            tok.revoked_at = now
    else:
        # Also allow optional refresh_token in body or revoke caller's active refresh tokens
        body = request.get_json(silent=True) or {}
        rt = body.get("refresh_token")
        if isinstance(rt, str) and rt:
            try:
                rt_jti = decode_token(rt)["jti"]
                tok = db.scalar(select(RefreshToken).where(RefreshToken.jti == rt_jti))
                if tok is not None and tok.user_id == user_id and tok.revoked_at is None:
                    tok.revoked_at = now
            except Exception as exc:
                logger.debug("Ignored invalid refresh token on logout: %s", type(exc).__name__)
        # Record access token JTI in blocklist extension
        revoked_access: set[str] = current_app.extensions.setdefault("revoked_access_jtis", set())
        revoked_access.add(jwt_data["jti"])

    record_access_log(db, action="LOGOUT", user_id=user_id, status_code=200)
    db.commit()
    return jsonify({"message": "Logged out successfully."}), 200


@auth_bp.get("/me")
@jwt_required()
def me():
    """Return authenticated user details."""
    user = get_current_user()
    return jsonify({"user": _serialize_user(user)}), 200
