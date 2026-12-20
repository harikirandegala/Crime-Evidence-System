"""Demo-only Tamper Simulation blueprint (strictly gated by DEMO_MODE=true)."""

from __future__ import annotations

from flask import Blueprint, current_app, jsonify
from flask_jwt_extended import jwt_required
from sqlalchemy import select

from app.audit import record_access_log
from app.errors import APIError
from app.extensions import get_db
from app.models import Evidence
from app.security.rbac import get_current_user
from app.storage.base import StorageProvider

demo_bp = Blueprint("demo", __name__, url_prefix="/api/v1/demo")


@demo_bp.post("/tamper/<evidence_id>")
@jwt_required()
def simulate_tamper(evidence_id: str):
    """Flip one byte in the stored encrypted file so verification detects tampering.

    Strictly disabled unless DEMO_MODE=true. Does NOT alter blockchain state or DB hashes.
    """
    if not current_app.config.get("DEMO_MODE", False):
        raise APIError(403, "DEMO_MODE_DISABLED", "Tamper demo is disabled outside DEMO_MODE.")

    user = get_current_user()
    db = get_db()
    evidence = db.scalar(select(Evidence).where(Evidence.evidence_id == evidence_id))
    if evidence is None:
        raise APIError(404, "EVIDENCE_NOT_FOUND", f"Evidence '{evidence_id}' not found.")

    storage: StorageProvider = current_app.extensions["storage_provider"]
    if storage.provider_name != "local":
        raise APIError(
            400,
            "DEMO_UNSUPPORTED_STORAGE",
            "Live byte-flip tamper demo is only supported with LocalEncryptedStorage.",
        )

    blob = bytearray(storage.load(evidence.storage_id))
    if len(blob) == 0:
        raise APIError(400, "EMPTY_BLOB", "Stored file is empty.")

    # Flip the least significant bit of the final byte (ciphertext/GCM tag area)
    blob[-1] ^= 0x01
    storage.save(evidence.storage_id, bytes(blob))

    record_access_log(
        db,
        action="TAMPER_DEMO",
        user_id=user.id,
        evidence_id=evidence.evidence_id,
        status_code=200,
        details={"storage_id": evidence.storage_id, "byte_offset": len(blob) - 1},
    )
    db.commit()

    return (
        jsonify(
            {
                "message": (
                    "Simulated storage tampering: flipped 1 byte in encrypted off-chain file."
                ),
                "evidence_id": evidence.evidence_id,
                "storage_id": evidence.storage_id,
                "byte_flipped_index": len(blob) - 1,
            }
        ),
        200,
    )
