"""Audit log blueprint for Administrators and Investigation Officers."""

from __future__ import annotations

from flask import Blueprint, jsonify, request
from sqlalchemy import func, select

from app.errors import APIError
from app.extensions import get_db
from app.models import AccessLog, Evidence, UserRole
from app.security.rbac import get_current_user, roles_required

audit_bp = Blueprint("audit", __name__, url_prefix="/api/v1/audit")


@audit_bp.get("")
@roles_required(UserRole.ADMIN, UserRole.INVESTIGATOR)
def list_audit_logs():
    """Return paginated audit log entries.

    Admins see all logs. Investigation Officers see logs scoped to evidence they registered
    or currently/historically hold.
    """
    user = get_current_user()
    db = get_db()

    page = max(1, int(request.args.get("page", 1)))
    per_page = min(100, max(1, int(request.args.get("per_page", 25))))
    action_filter = request.args.get("action", "").strip()
    evidence_filter = request.args.get("evidence_id", "").strip()
    user_filter = request.args.get("user_id", "").strip()

    stmt = select(AccessLog)
    if user.role == UserRole.INVESTIGATOR:
        assigned_ids = select(Evidence.evidence_id).where(
            (Evidence.registered_by_id == user.id) | (Evidence.current_custodian_id == user.id)
        )
        stmt = stmt.where(AccessLog.evidence_id.in_(assigned_ids))

    if action_filter:
        stmt = stmt.where(AccessLog.action == action_filter)
    if evidence_filter:
        stmt = stmt.where(AccessLog.evidence_id == evidence_filter)
    if user_filter:
        if user.role != UserRole.ADMIN:
            raise APIError(
                403, "FORBIDDEN", "Only administrators can filter audit logs by user_id."
            )
        stmt = stmt.where(AccessLog.user_id == user_filter)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(AccessLog.created_at.desc()).offset((page - 1) * per_page).limit(per_page)
    ).all()

    return (
        jsonify(
            {
                "items": [
                    {
                        "id": row.id,
                        "user_id": row.user_id,
                        "username": row.user.username if row.user else None,
                        "user_role": row.user.role.value if row.user else None,
                        "evidence_id": row.evidence_id,
                        "action": row.action,
                        "ip_address": row.ip_address,
                        "status_code": row.status_code,
                        "details": row.details,
                        "created_at": row.created_at.isoformat(),
                    }
                    for row in rows
                ],
                "pagination": {"page": page, "per_page": per_page, "total": total},
            }
        ),
        200,
    )
