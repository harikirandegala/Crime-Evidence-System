"""RBAC role enforcement and audit-safe user identity helpers."""

from __future__ import annotations

from collections.abc import Callable
from functools import wraps
from typing import Any

from flask_jwt_extended import get_jwt_identity, verify_jwt_in_request

from app.errors import APIError
from app.extensions import get_db
from app.models import User, UserRole


def get_current_user() -> User:
    """Resolve and validate the active authenticated User from the current JWT."""
    identity = get_jwt_identity()
    if not identity:
        raise APIError(401, "UNAUTHORIZED", "Missing authentication identity.")
    db = get_db()
    user = db.get(User, identity)
    if user is None:
        raise APIError(401, "UNAUTHORIZED", "Authenticated user account no longer exists.")
    if not user.is_active:
        raise APIError(403, "ACCOUNT_DISABLED", "User account has been deactivated.")
    return user


def roles_required(*allowed_roles: UserRole) -> Callable[..., Any]:
    """Decorator enforcing least-privilege RBAC (default deny if role not listed)."""

    def decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
        @wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            verify_jwt_in_request()
            user = get_current_user()
            if allowed_roles and user.role not in allowed_roles:
                raise APIError(
                    403,
                    "FORBIDDEN",
                    f"Role '{user.role.value}' is not authorized for this action.",
                )
            return fn(*args, **kwargs)

        return wrapper

    return decorator
