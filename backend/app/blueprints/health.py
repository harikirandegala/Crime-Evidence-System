"""Health check endpoint inspecting API, database, blockchain, and off-chain storage."""

from __future__ import annotations

from flask import Blueprint, current_app, jsonify
from sqlalchemy import text

from app.extensions import get_db

health_bp = Blueprint("health", __name__, url_prefix="/api/v1/health")


@health_bp.get("")
def health_check():
    """Return live status of API, Database, Blockchain node/contract, and StorageProvider."""
    db_ok = True
    db_detail = "ok"
    try:
        get_db().execute(text("SELECT 1"))
    except Exception as exc:
        db_ok = False
        db_detail = str(exc)

    storage = current_app.extensions["storage_provider"]
    storage_ok, storage_detail = storage.health_check()

    chain = current_app.extensions["blockchain_client"]
    chain_ok, chain_detail = chain.health_check()

    core_ok = db_ok and storage_ok
    overall_status = "ok" if (core_ok and chain_ok) else ("degraded" if core_ok else "unhealthy")

    return jsonify(
        {
            "status": overall_status,
            "demo_mode": bool(current_app.config.get("DEMO_MODE", False)),
            "components": {
                "api": {"ok": True},
                "database": {"ok": db_ok, "detail": db_detail},
                "storage": {
                    "ok": storage_ok,
                    "provider": storage.provider_name,
                    "detail": storage_detail,
                },
                "blockchain": {"ok": chain_ok, **chain_detail},
            },
        }
    ), (200 if core_ok else 503)
