"""Audit logging helper recording every read, download, auth, and custody action."""

from __future__ import annotations

import json
from typing import Any

from flask import has_request_context, request
from sqlalchemy.orm import Session

from app.models import AccessLog


def record_access_log(
    db: Session,
    *,
    action: str,
    user_id: str | None = None,
    evidence_id: str | None = None,
    status_code: int = 200,
    details: dict[str, Any] | str | None = None,
) -> AccessLog:
    """Append an immutable AccessLog row to the current database session."""
    ip_addr = ""
    user_agent = ""
    if has_request_context():
        ip_addr = (request.remote_addr or "")[:64]
        user_agent = (request.headers.get("User-Agent") or "")[:255]

    detail_str = json.dumps(details, default=str) if isinstance(details, dict) else (details or "")
    entry = AccessLog(
        user_id=user_id,
        evidence_id=evidence_id,
        action=action,
        ip_address=ip_addr,
        user_agent=user_agent,
        status_code=status_code,
        details=detail_str,
    )
    db.add(entry)
    return entry
