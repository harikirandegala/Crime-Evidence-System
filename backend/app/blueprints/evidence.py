"""Evidence registration, custody transfers, forensic analysis, verification, and audit."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime

from flask import Blueprint, current_app, jsonify, request, send_file
from flask_jwt_extended import jwt_required
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.audit import record_access_log
from app.blockchain.client import BlockchainClient, BlockchainError
from app.crypto.aes_gcm import EncryptionError, decrypt_bytes, encrypt_bytes
from app.crypto.hashing import detect_and_validate_file, sha256_bytes, sha256_stream
from app.errors import APIError
from app.extensions import get_db, limiter
from app.models import (
    AccessLog,
    CustodyEvent,
    Evidence,
    EvidenceStatus,
    EvidenceType,
    ForensicReport,
    User,
    UserRole,
    VerificationLog,
    utcnow,
)
from app.schemas import ActionNoteRequest, EvidenceMetadataForm, TransferRequest
from app.security.rbac import get_current_user, roles_required
from app.storage.base import StorageProvider

evidence_bp = Blueprint("evidence", __name__, url_prefix="/api/v1/evidence")

ELIGIBLE_CUSTODIAN_ROLES = {
    UserRole.POLICE,
    UserRole.INVESTIGATOR,
    UserRole.FORENSIC,
    UserRole.COURT,
}


def _chain_client() -> BlockchainClient:
    return current_app.extensions["blockchain_client"]


def _storage_provider() -> StorageProvider:
    return current_app.extensions["storage_provider"]


def _serialize_user_ref(user: User | None) -> dict[str, object] | None:
    if user is None:
        return None
    return {
        "id": user.id,
        "username": user.username,
        "full_name": user.full_name,
        "role": user.role.value,
        "badge_or_dept_id": user.badge_or_dept_id,
    }


def _serialize_evidence(ev: Evidence) -> dict[str, object]:
    return {
        "id": ev.id,
        "evidence_id": ev.evidence_id,
        "case_ref": ev.case_ref,
        "title": ev.title,
        "description": ev.description,
        "evidence_type": ev.evidence_type.value,
        "collection_location": ev.collection_location,
        "collected_at": ev.collected_at.isoformat(),
        "original_filename": ev.original_filename,
        "content_type": ev.content_type,
        "file_size_bytes": ev.file_size_bytes,
        "plaintext_sha256": ev.plaintext_sha256,
        "ciphertext_sha256": ev.ciphertext_sha256,
        "storage_provider": ev.storage_provider,
        "storage_id": ev.storage_id,
        "metadata_uri": ev.metadata_uri,
        "metadata_hash": ev.metadata_hash,
        "status": ev.status.value,
        "registered_by": _serialize_user_ref(ev.registered_by),
        "current_custodian": _serialize_user_ref(ev.current_custodian),
        "pending_custodian": _serialize_user_ref(ev.pending_custodian),
        "tx_hash": ev.tx_hash,
        "block_number": ev.block_number,
        "created_at": ev.created_at.isoformat(),
        "updated_at": ev.updated_at.isoformat(),
    }


def _user_can_view_evidence(db: Session, user: User, ev: Evidence) -> bool:
    if user.role == UserRole.ADMIN:
        return True
    if (
        ev.registered_by_id == user.id
        or ev.current_custodian_id == user.id
        or ev.pending_custodian_id == user.id
    ):
        return True
    if user.role == UserRole.COURT and ev.status in {
        EvidenceStatus.VERIFIED,
        EvidenceStatus.PRESENTED,
        EvidenceStatus.ARCHIVED,
    }:
        return True
    participated = db.scalar(
        select(CustodyEvent.id).where(
            CustodyEvent.evidence_id == ev.evidence_id,
            or_(CustodyEvent.from_user_id == user.id, CustodyEvent.to_user_id == user.id),
        )
    )
    return participated is not None


def _get_evidence_or_404(db: Session, evidence_id: str) -> Evidence:
    ev = db.scalar(select(Evidence).where(Evidence.evidence_id == evidence_id))
    if ev is None:
        raise APIError(404, "EVIDENCE_NOT_FOUND", f"Evidence '{evidence_id}' not found.")
    return ev


def _get_visible_evidence(db: Session, user: User, evidence_id: str) -> Evidence:
    ev = _get_evidence_or_404(db, evidence_id)
    if not _user_can_view_evidence(db, user, ev):
        raise APIError(403, "FORBIDDEN", "You do not have access to this evidence item.")
    return ev


@evidence_bp.post("")
@roles_required(UserRole.POLICE, UserRole.INVESTIGATOR)
@limiter.limit("30 per minute")
def register_evidence():
    """Register new evidence: validate -> hash -> encrypt -> store -> anchor on-chain -> persist DB.

    Supports Idempotency-Key header and guarantees atomic rollback of storage and DB if the
    blockchain transaction fails.
    """
    user = get_current_user()
    db = get_db()

    idem_key = (request.headers.get("Idempotency-Key") or "").strip() or None
    if idem_key:
        existing_idem = db.scalar(select(Evidence).where(Evidence.idempotency_key == idem_key))
        if existing_idem is not None:
            return (
                jsonify({"evidence": _serialize_evidence(existing_idem), "idempotent": True}),
                200,
            )

    uploaded = request.files.get("file")
    if uploaded is None or not uploaded.filename:
        raise APIError(400, "FILE_REQUIRED", "An evidence file upload ('file') is required.")

    form_data = EvidenceMetadataForm.model_validate(request.form.to_dict())
    evidence_id = form_data.evidence_id or (
        f"EVD-{datetime.now(UTC).strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
    )

    if db.scalar(select(Evidence.id).where(Evidence.evidence_id == evidence_id)) is not None:
        raise APIError(409, "DUPLICATE_EVIDENCE_ID", f"Evidence ID '{evidence_id}' already exists.")

    # Stream SHA-256 on original bytes & validate magic header
    plaintext_sha256, total_bytes = sha256_stream(uploaded.stream)
    if total_bytes == 0:
        raise APIError(400, "EMPTY_FILE", "Uploaded evidence file is empty.")

    uploaded.stream.seek(0)
    header = uploaded.stream.read(64)
    uploaded.stream.seek(0)
    try:
        safe_filename, detected_mime = detect_and_validate_file(
            uploaded.filename, header, current_app.config["ALLOWED_EXTENSIONS"]
        )
    except ValueError as exc:
        raise APIError(400, "INVALID_FILE_TYPE", str(exc)) from exc

    plaintext_bytes = uploaded.stream.read()
    encrypted_blob = encrypt_bytes(
        plaintext_bytes, current_app.config["AES_MASTER_KEY"], evidence_id
    )
    ciphertext_sha256 = sha256_bytes(encrypted_blob)

    collected_at = form_data.collected_at or utcnow()
    if collected_at.tzinfo is None:
        collected_at = collected_at.replace(tzinfo=UTC)

    canonical_meta = json.dumps(
        {
            "evidence_id": evidence_id,
            "case_ref": form_data.case_ref,
            "evidence_type": form_data.evidence_type.value,
            "collection_location": form_data.collection_location,
            "collected_at": collected_at.isoformat(),
            "plaintext_sha256": plaintext_sha256,
        },
        sort_keys=True,
    )
    metadata_hash = sha256_bytes(canonical_meta.encode("utf-8"))
    metadata_uri = f"meta://{evidence_id}"

    storage = _storage_provider()
    candidate_storage_id = f"{evidence_id}_{uuid.uuid4().hex[:8]}.enc"
    stored_id = storage.save(candidate_storage_id, encrypted_blob)

    chain = _chain_client()
    try:
        receipt = chain.register_evidence(
            actor_role=user.role,
            actor_wallet=user.wallet_address,
            evidence_id=evidence_id,
            plaintext_sha256=plaintext_sha256,
            storage_id=stored_id,
            metadata_uri=metadata_uri,
            metadata_hash=metadata_hash,
            note=form_data.note,
        )
    except BlockchainError as exc:
        storage.delete(stored_id)
        db.rollback()
        raise APIError(502, "CHAIN_WRITE_FAILED", f"Blockchain registration failed: {exc}") from exc

    try:
        ev = Evidence(
            evidence_id=evidence_id,
            case_ref=form_data.case_ref,
            title=form_data.title,
            description=form_data.description,
            evidence_type=form_data.evidence_type,
            collection_location=form_data.collection_location,
            collected_at=collected_at,
            original_filename=safe_filename,
            content_type=detected_mime,
            file_size_bytes=total_bytes,
            plaintext_sha256=plaintext_sha256,
            ciphertext_sha256=ciphertext_sha256,
            storage_provider=storage.provider_name,
            storage_id=stored_id,
            metadata_uri=metadata_uri,
            metadata_hash=metadata_hash,
            status=EvidenceStatus.IN_CUSTODY,
            registered_by_id=user.id,
            current_custodian_id=user.id,
            tx_hash=receipt.tx_hash,
            block_number=receipt.block_number,
            idempotency_key=idem_key,
        )
        db.add(ev)
        db.flush()

        db.add(
            CustodyEvent(
                evidence_id=evidence_id,
                action="COLLECTED_AND_REGISTERED",
                from_user_id=None,
                to_user_id=user.id,
                note=form_data.note,
                tx_hash=receipt.tx_hash,
                block_number=receipt.block_number,
                event_timestamp=receipt.timestamp,
            )
        )
        record_access_log(
            db,
            action="REGISTER",
            user_id=user.id,
            evidence_id=evidence_id,
            status_code=201,
            details={"tx_hash": receipt.tx_hash, "sha256": plaintext_sha256},
        )
        db.commit()
    except Exception as exc:
        db.rollback()
        storage.delete(stored_id)
        raise APIError(500, "DB_PERSIST_FAILED", "Failed to persist evidence record.") from exc

    db.refresh(ev)
    return jsonify({"evidence": _serialize_evidence(ev)}), 201


@evidence_bp.get("")
@jwt_required()
def list_evidence():
    """Search and filter evidence records accessible to the authenticated role."""
    user = get_current_user()
    db = get_db()

    page = max(1, int(request.args.get("page", 1)))
    per_page = min(100, max(1, int(request.args.get("per_page", 20))))
    search = request.args.get("search", "").strip()
    status_filter = request.args.get("status", "").strip()
    type_filter = request.args.get("evidence_type", "").strip()
    case_ref = request.args.get("case_ref", "").strip()
    date_from = request.args.get("date_from", "").strip()
    date_to = request.args.get("date_to", "").strip()

    stmt = select(Evidence)

    if user.role != UserRole.ADMIN:
        participated_ids = select(CustodyEvent.evidence_id).where(
            or_(CustodyEvent.from_user_id == user.id, CustodyEvent.to_user_id == user.id)
        )
        visibility_cond = (
            (Evidence.registered_by_id == user.id)
            | (Evidence.current_custodian_id == user.id)
            | (Evidence.pending_custodian_id == user.id)
            | Evidence.evidence_id.in_(participated_ids)
        )
        if user.role == UserRole.COURT:
            visibility_cond = visibility_cond | Evidence.status.in_(
                [EvidenceStatus.VERIFIED, EvidenceStatus.PRESENTED, EvidenceStatus.ARCHIVED]
            )
        stmt = stmt.where(visibility_cond)

    if search:
        like_term = f"%{search}%"
        stmt = stmt.where(
            or_(
                Evidence.evidence_id.ilike(like_term),
                Evidence.title.ilike(like_term),
                Evidence.case_ref.ilike(like_term),
                Evidence.plaintext_sha256.ilike(like_term),
            )
        )
    if status_filter:
        try:
            stmt = stmt.where(Evidence.status == EvidenceStatus(status_filter))
        except ValueError as exc:
            raise APIError(400, "INVALID_STATUS", f"Unknown status '{status_filter}'.") from exc
    if type_filter:
        try:
            stmt = stmt.where(Evidence.evidence_type == EvidenceType(type_filter))
        except ValueError as exc:
            raise APIError(400, "INVALID_TYPE", f"Unknown evidence_type '{type_filter}'.") from exc
    if case_ref:
        stmt = stmt.where(Evidence.case_ref == case_ref)
    if date_from:
        stmt = stmt.where(Evidence.created_at >= datetime.fromisoformat(date_from))
    if date_to:
        stmt = stmt.where(Evidence.created_at <= datetime.fromisoformat(date_to))

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    items = db.scalars(
        stmt.order_by(Evidence.created_at.desc()).offset((page - 1) * per_page).limit(per_page)
    ).all()

    return (
        jsonify(
            {
                "items": [_serialize_evidence(ev) for ev in items],
                "pagination": {"page": page, "per_page": per_page, "total": total},
            }
        ),
        200,
    )


@evidence_bp.get("/<evidence_id>")
@jwt_required()
def get_evidence_detail(evidence_id: str):
    """Fetch evidence detail and log READ access."""
    user = get_current_user()
    db = get_db()
    ev = _get_visible_evidence(db, user, evidence_id)
    record_access_log(db, action="READ", user_id=user.id, evidence_id=ev.evidence_id)
    db.commit()
    return jsonify({"evidence": _serialize_evidence(ev)}), 200


@evidence_bp.get("/<evidence_id>/download")
@roles_required(UserRole.POLICE, UserRole.INVESTIGATOR, UserRole.FORENSIC, UserRole.COURT)
def download_evidence_file(evidence_id: str):
    """Decrypt and stream the original evidence file to authorized operational roles."""
    import io

    user = get_current_user()
    db = get_db()
    ev = _get_visible_evidence(db, user, evidence_id)
    storage = _storage_provider()
    try:
        blob = storage.load(ev.storage_id)
        plaintext = decrypt_bytes(blob, current_app.config["AES_MASTER_KEY"], ev.evidence_id)
    except (EncryptionError, Exception) as exc:
        record_access_log(
            db,
            action="DOWNLOAD_FAILED",
            user_id=user.id,
            evidence_id=ev.evidence_id,
            status_code=500,
            details={"error": str(exc)},
        )
        db.commit()
        raise APIError(
            409,
            "DECRYPTION_FAILED",
            "Stored evidence file failed AES-256-GCM integrity verification during decryption.",
        ) from exc

    record_access_log(db, action="DOWNLOAD", user_id=user.id, evidence_id=ev.evidence_id)
    db.commit()
    return send_file(
        io.BytesIO(plaintext),
        mimetype=ev.content_type,
        as_attachment=True,
        download_name=ev.original_filename,
    )


@evidence_bp.get("/<evidence_id>/forensic-reports/<report_id>/download")
@roles_required(UserRole.POLICE, UserRole.INVESTIGATOR, UserRole.FORENSIC, UserRole.COURT)
def download_forensic_report(evidence_id: str, report_id: str):
    """Decrypt and stream an encrypted forensic lab report attachment."""
    import io

    user = get_current_user()
    db = get_db()
    ev = _get_visible_evidence(db, user, evidence_id)
    report = db.scalar(
        select(ForensicReport).where(
            ForensicReport.id == report_id, ForensicReport.evidence_id == ev.evidence_id
        )
    )
    if report is None:
        raise APIError(404, "REPORT_NOT_FOUND", "Forensic report not found.")

    blob = _storage_provider().load(report.storage_id)
    plaintext = decrypt_bytes(blob, current_app.config["AES_MASTER_KEY"], ev.evidence_id)
    record_access_log(
        db,
        action="DOWNLOAD_FORENSIC_REPORT",
        user_id=user.id,
        evidence_id=ev.evidence_id,
        details={"forensic_report_id": report.id},
    )
    db.commit()
    return send_file(
        io.BytesIO(plaintext),
        mimetype=report.content_type,
        as_attachment=True,
        download_name=report.original_filename,
    )


@evidence_bp.get("/<evidence_id>/history")
@jwt_required()
def get_evidence_history(evidence_id: str):
    """Return custody timeline, verification logs, forensic reports, and scoped access logs."""
    user = get_current_user()
    db = get_db()
    ev = _get_visible_evidence(db, user, evidence_id)

    verifications = db.scalars(
        select(VerificationLog)
        .where(VerificationLog.evidence_id == ev.evidence_id)
        .order_by(VerificationLog.created_at.desc())
    ).all()

    payload: dict[str, object] = {
        "evidence_id": ev.evidence_id,
        "custody_events": [
            {
                "id": ce.id,
                "action": ce.action,
                "from_user": _serialize_user_ref(ce.from_user),
                "to_user": _serialize_user_ref(ce.to_user),
                "note": ce.note,
                "tx_hash": ce.tx_hash,
                "block_number": ce.block_number,
                "event_timestamp": ce.event_timestamp.isoformat(),
            }
            for ce in ev.custody_events
        ],
        "forensic_reports": [
            {
                "id": fr.id,
                "original_filename": fr.original_filename,
                "content_type": fr.content_type,
                "file_size_bytes": fr.file_size_bytes,
                "plaintext_sha256": fr.plaintext_sha256,
                "summary": fr.summary,
                "uploaded_by": _serialize_user_ref(fr.uploaded_by),
                "created_at": fr.created_at.isoformat(),
            }
            for fr in ev.forensic_reports
        ],
        "verification_logs": [
            {
                "id": vl.id,
                "mode": vl.mode,
                "ciphertext_intact": vl.ciphertext_intact,
                "plaintext_intact": vl.plaintext_intact,
                "overall_result": vl.overall_result,
                "expected_sha256": vl.expected_sha256,
                "computed_sha256": vl.computed_sha256,
                "failure_reason": vl.failure_reason,
                "verified_by": _serialize_user_ref(vl.verified_by),
                "tx_hash": vl.tx_hash,
                "block_number": vl.block_number,
                "created_at": vl.created_at.isoformat(),
            }
            for vl in verifications
        ],
    }

    if user.role in {UserRole.ADMIN, UserRole.INVESTIGATOR}:
        logs = db.scalars(
            select(AccessLog)
            .where(AccessLog.evidence_id == ev.evidence_id)
            .order_by(AccessLog.created_at.desc())
        ).all()
        payload["access_logs"] = [
            {
                "id": al.id,
                "action": al.action,
                "user": _serialize_user_ref(al.user),
                "ip_address": al.ip_address,
                "status_code": al.status_code,
                "details": al.details,
                "created_at": al.created_at.isoformat(),
            }
            for al in logs
        ]

    return jsonify(payload), 200


@evidence_bp.post("/<evidence_id>/transfer")
@roles_required(UserRole.POLICE, UserRole.INVESTIGATOR, UserRole.FORENSIC)
def request_transfer(evidence_id: str):
    """Request custody transfer to another eligible custodian."""
    user = get_current_user()
    db = get_db()
    ev = _get_evidence_or_404(db, evidence_id)
    if ev.current_custodian_id != user.id:
        raise APIError(403, "NOT_CUSTODIAN", "Only the current custodian can request a transfer.")
    if ev.status not in {EvidenceStatus.IN_CUSTODY, EvidenceStatus.VERIFIED}:
        raise APIError(
            409,
            "INVALID_STATUS",
            f"Cannot transfer evidence in status '{ev.status.value}'.",
        )

    payload = TransferRequest.model_validate(request.get_json(silent=True) or {})
    target = db.get(User, payload.to_user_id)
    if target is None or not target.is_active:
        raise APIError(404, "RECIPIENT_NOT_FOUND", "Target custodian not found or inactive.")
    if target.id == user.id:
        raise APIError(400, "INVALID_RECIPIENT", "Cannot transfer custody to yourself.")
    if target.role not in ELIGIBLE_CUSTODIAN_ROLES:
        raise APIError(400, "INVALID_RECIPIENT", f"Role '{target.role.value}' cannot hold custody.")

    chain = _chain_client()
    to_addr = chain.resolve_address(target.role, target.wallet_address)
    try:
        receipt = chain.request_transfer(
            actor_role=user.role,
            actor_wallet=user.wallet_address,
            evidence_id=ev.evidence_id,
            to_address=to_addr,
            note=payload.note,
        )
    except BlockchainError as exc:
        raise APIError(502, "CHAIN_WRITE_FAILED", f"Chain transfer request failed: {exc}") from exc

    ev.status = EvidenceStatus.IN_TRANSIT
    ev.pending_custodian_id = target.id
    db.add(
        CustodyEvent(
            evidence_id=ev.evidence_id,
            action="TRANSFER_REQUESTED",
            from_user_id=user.id,
            to_user_id=target.id,
            note=payload.note,
            tx_hash=receipt.tx_hash,
            block_number=receipt.block_number,
            event_timestamp=receipt.timestamp,
        )
    )
    record_access_log(
        db,
        action="TRANSFER_REQUEST",
        user_id=user.id,
        evidence_id=ev.evidence_id,
        details={"to_user_id": target.id, "tx_hash": receipt.tx_hash},
    )
    db.commit()
    db.refresh(ev)
    return jsonify({"evidence": _serialize_evidence(ev), "tx_hash": receipt.tx_hash}), 200


@evidence_bp.post("/<evidence_id>/transfer/accept")
@roles_required(UserRole.POLICE, UserRole.INVESTIGATOR, UserRole.FORENSIC, UserRole.COURT)
def accept_transfer(evidence_id: str):
    """Accept an incoming custody transfer."""
    user = get_current_user()
    db = get_db()
    ev = _get_evidence_or_404(db, evidence_id)
    if ev.status != EvidenceStatus.IN_TRANSIT:
        raise APIError(409, "INVALID_STATUS", "Evidence is not currently in transit.")
    if ev.pending_custodian_id != user.id:
        raise APIError(403, "NOT_PENDING_CUSTODIAN", "Only the pending recipient can accept.")

    payload = ActionNoteRequest.model_validate(request.get_json(silent=True) or {})
    chain = _chain_client()
    try:
        receipt = chain.accept_transfer(
            actor_role=user.role,
            actor_wallet=user.wallet_address,
            evidence_id=ev.evidence_id,
            note=payload.note,
        )
    except BlockchainError as exc:
        raise APIError(502, "CHAIN_WRITE_FAILED", f"Chain transfer accept failed: {exc}") from exc

    prev_custodian_id = ev.current_custodian_id
    ev.current_custodian_id = user.id
    ev.pending_custodian_id = None
    ev.status = EvidenceStatus.IN_CUSTODY
    db.add(
        CustodyEvent(
            evidence_id=ev.evidence_id,
            action="TRANSFER_ACCEPTED",
            from_user_id=prev_custodian_id,
            to_user_id=user.id,
            note=payload.note,
            tx_hash=receipt.tx_hash,
            block_number=receipt.block_number,
            event_timestamp=receipt.timestamp,
        )
    )
    record_access_log(
        db,
        action="TRANSFER_ACCEPT",
        user_id=user.id,
        evidence_id=ev.evidence_id,
        details={"tx_hash": receipt.tx_hash},
    )
    db.commit()
    db.refresh(ev)
    return jsonify({"evidence": _serialize_evidence(ev), "tx_hash": receipt.tx_hash}), 200


@evidence_bp.post("/<evidence_id>/transfer/reject")
@roles_required(UserRole.POLICE, UserRole.INVESTIGATOR, UserRole.FORENSIC, UserRole.COURT)
def reject_transfer(evidence_id: str):
    """Reject an incoming custody transfer and restore prior status from chain."""
    user = get_current_user()
    db = get_db()
    ev = _get_evidence_or_404(db, evidence_id)
    if ev.status != EvidenceStatus.IN_TRANSIT:
        raise APIError(409, "INVALID_STATUS", "Evidence is not currently in transit.")
    if ev.pending_custodian_id != user.id:
        raise APIError(403, "NOT_PENDING_CUSTODIAN", "Only the pending recipient can reject.")

    payload = ActionNoteRequest.model_validate(request.get_json(silent=True) or {})
    chain = _chain_client()
    try:
        receipt = chain.reject_transfer(
            actor_role=user.role,
            actor_wallet=user.wallet_address,
            evidence_id=ev.evidence_id,
            note=payload.note,
        )
        onchain = chain.get_evidence(ev.evidence_id)
    except BlockchainError as exc:
        raise APIError(502, "CHAIN_WRITE_FAILED", f"Chain transfer reject failed: {exc}") from exc

    ev.pending_custodian_id = None
    ev.status = onchain.status
    db.add(
        CustodyEvent(
            evidence_id=ev.evidence_id,
            action="TRANSFER_REJECTED",
            from_user_id=user.id,
            to_user_id=ev.current_custodian_id,
            note=payload.note,
            tx_hash=receipt.tx_hash,
            block_number=receipt.block_number,
            event_timestamp=receipt.timestamp,
        )
    )
    record_access_log(
        db,
        action="TRANSFER_REJECT",
        user_id=user.id,
        evidence_id=ev.evidence_id,
        details={"tx_hash": receipt.tx_hash},
    )
    db.commit()
    db.refresh(ev)
    return jsonify({"evidence": _serialize_evidence(ev), "tx_hash": receipt.tx_hash}), 200


@evidence_bp.post("/<evidence_id>/analysis/start")
@roles_required(UserRole.FORENSIC)
def start_analysis(evidence_id: str):
    """Transition evidence to UnderAnalysis (Forensic custodian only)."""
    user = get_current_user()
    db = get_db()
    ev = _get_evidence_or_404(db, evidence_id)
    if ev.current_custodian_id != user.id:
        raise APIError(
            403, "NOT_CUSTODIAN", "Only the Forensic Expert holding custody can analyse."
        )
    if ev.status != EvidenceStatus.IN_CUSTODY:
        raise APIError(409, "INVALID_STATUS", "Evidence must be InCustody to start analysis.")

    payload = ActionNoteRequest.model_validate(request.get_json(silent=True) or {})
    chain = _chain_client()
    try:
        receipt = chain.mark_under_analysis(
            actor_role=user.role,
            actor_wallet=user.wallet_address,
            evidence_id=ev.evidence_id,
            note=payload.note or "Forensic examination started",
        )
    except BlockchainError as exc:
        raise APIError(502, "CHAIN_WRITE_FAILED", f"Chain call failed: {exc}") from exc

    ev.status = EvidenceStatus.UNDER_ANALYSIS
    db.add(
        CustodyEvent(
            evidence_id=ev.evidence_id,
            action="ANALYSIS_STARTED",
            from_user_id=user.id,
            to_user_id=user.id,
            note=payload.note or "Forensic examination started",
            tx_hash=receipt.tx_hash,
            block_number=receipt.block_number,
            event_timestamp=receipt.timestamp,
        )
    )
    record_access_log(db, action="ANALYSIS_START", user_id=user.id, evidence_id=ev.evidence_id)
    db.commit()
    db.refresh(ev)
    return jsonify({"evidence": _serialize_evidence(ev), "tx_hash": receipt.tx_hash}), 200


@evidence_bp.post("/<evidence_id>/analysis/complete")
@roles_required(UserRole.FORENSIC)
def complete_analysis(evidence_id: str):
    """Complete forensic analysis, optionally storing an encrypted forensic report attachment."""
    user = get_current_user()
    db = get_db()
    ev = _get_evidence_or_404(db, evidence_id)
    if ev.current_custodian_id != user.id:
        raise APIError(
            403, "NOT_CUSTODIAN", "Only the Forensic Expert holding custody can complete."
        )
    if ev.status != EvidenceStatus.UNDER_ANALYSIS:
        raise APIError(409, "INVALID_STATUS", "Evidence must be UnderAnalysis to complete.")

    note = (request.form.get("note") if request.form else None) or (
        (request.get_json(silent=True) or {}).get("note", "Forensic analysis completed")
    )
    report_file = request.files.get("report_file")

    storage = _storage_provider()
    saved_report_id: str | None = None
    report_record: ForensicReport | None = None

    if report_file and report_file.filename:
        rep_sha, rep_size = sha256_stream(report_file.stream)
        if rep_size == 0:
            raise APIError(400, "EMPTY_FILE", "Forensic report file is empty.")
        report_file.stream.seek(0)
        header = report_file.stream.read(64)
        report_file.stream.seek(0)
        try:
            safe_name, mime = detect_and_validate_file(
                report_file.filename, header, current_app.config["ALLOWED_EXTENSIONS"]
            )
        except ValueError as exc:
            raise APIError(400, "INVALID_FILE_TYPE", str(exc)) from exc

        enc_rep = encrypt_bytes(
            report_file.stream.read(), current_app.config["AES_MASTER_KEY"], ev.evidence_id
        )
        rep_cipher_sha = sha256_bytes(enc_rep)
        saved_report_id = storage.save(
            f"{ev.evidence_id}_report_{uuid.uuid4().hex[:8]}.enc", enc_rep
        )
        report_record = ForensicReport(
            evidence_id=ev.evidence_id,
            uploaded_by_id=user.id,
            original_filename=safe_name,
            content_type=mime,
            file_size_bytes=rep_size,
            plaintext_sha256=rep_sha,
            ciphertext_sha256=rep_cipher_sha,
            storage_provider=storage.provider_name,
            storage_id=saved_report_id,
            summary=note,
        )
        note = f"{note} | Report SHA-256: {rep_sha}"

    chain = _chain_client()
    try:
        receipt = chain.complete_analysis(
            actor_role=user.role,
            actor_wallet=user.wallet_address,
            evidence_id=ev.evidence_id,
            note=note,
        )
    except BlockchainError as exc:
        if saved_report_id:
            storage.delete(saved_report_id)
        raise APIError(502, "CHAIN_WRITE_FAILED", f"Chain call failed: {exc}") from exc

    ev.status = EvidenceStatus.IN_CUSTODY
    if report_record is not None:
        db.add(report_record)
    db.add(
        CustodyEvent(
            evidence_id=ev.evidence_id,
            action="ANALYSIS_COMPLETED",
            from_user_id=user.id,
            to_user_id=user.id,
            note=note,
            tx_hash=receipt.tx_hash,
            block_number=receipt.block_number,
            event_timestamp=receipt.timestamp,
        )
    )
    record_access_log(db, action="ANALYSIS_COMPLETE", user_id=user.id, evidence_id=ev.evidence_id)
    db.commit()
    db.refresh(ev)
    return jsonify({"evidence": _serialize_evidence(ev), "tx_hash": receipt.tx_hash}), 200


@evidence_bp.post("/<evidence_id>/verify")
@roles_required(UserRole.FORENSIC, UserRole.COURT)
def verify_evidence(evidence_id: str):
    """Verify stored or candidate file against ciphertext and on-chain plaintext SHA-256."""
    user = get_current_user()
    db = get_db()
    ev = _get_visible_evidence(db, user, evidence_id)
    if ev.status in {EvidenceStatus.ARCHIVED, EvidenceStatus.TAMPERED}:
        raise APIError(
            409,
            "TERMINAL_STATE",
            f"Evidence is already in terminal state '{ev.status.value}'.",
        )

    chain = _chain_client()
    onchain = chain.get_evidence(ev.evidence_id)
    expected_onchain_sha = onchain.sha256_hash.lower()

    storage = _storage_provider()
    blob = storage.load(ev.storage_id)
    computed_ciphertext_sha = sha256_bytes(blob)
    ciphertext_intact = computed_ciphertext_sha == ev.ciphertext_sha256

    candidate_file = request.files.get("file")
    mode = "uploaded_candidate" if (candidate_file and candidate_file.filename) else "stored"

    failure_reasons: list[str] = []
    if not ciphertext_intact:
        failure_reasons.append(
            "Ciphertext SHA-256 mismatch (off-chain storage corruption or tampering detected)"
        )

    if mode == "uploaded_candidate":
        assert candidate_file is not None
        computed_plaintext_sha, _ = sha256_stream(candidate_file.stream)
        plaintext_intact = computed_plaintext_sha == expected_onchain_sha
        if not plaintext_intact:
            failure_reasons.append("Uploaded candidate SHA-256 does not match on-chain hash")
        chain_candidate_hash = computed_plaintext_sha
    else:
        try:
            plaintext = decrypt_bytes(blob, current_app.config["AES_MASTER_KEY"], ev.evidence_id)
            computed_plaintext_sha = sha256_bytes(plaintext)
            plaintext_intact = computed_plaintext_sha == expected_onchain_sha
            if not plaintext_intact:
                failure_reasons.append("Decrypted plaintext SHA-256 does not match on-chain hash")
            chain_candidate_hash = computed_plaintext_sha
        except EncryptionError:
            plaintext_intact = False
            # Corrupted ciphertext/tag prevents decryption; anchor corrupted digest on-chain
            computed_plaintext_sha = computed_ciphertext_sha
            chain_candidate_hash = computed_ciphertext_sha
            failure_reasons.append("AES-256-GCM decryption/authentication tag check failed")

    # Ensure if storage ciphertext was corrupted, chain status also transitions to Tampered
    effective_chain_hash = (
        chain_candidate_hash
        if (ciphertext_intact and plaintext_intact)
        else (
            chain_candidate_hash
            if chain_candidate_hash != expected_onchain_sha
            else computed_ciphertext_sha
        )
    )

    try:
        receipt = chain.verify_hash(
            actor_role=user.role,
            actor_wallet=user.wallet_address,
            evidence_id=ev.evidence_id,
            candidate_sha256=effective_chain_hash,
        )
        updated_chain_ev = chain.get_evidence(ev.evidence_id)
    except BlockchainError as exc:
        raise APIError(502, "CHAIN_WRITE_FAILED", f"On-chain verification failed: {exc}") from exc

    overall_intact = ciphertext_intact and plaintext_intact
    overall_result = "INTACT" if overall_intact else "TAMPERED"
    failure_reason = "; ".join(failure_reasons)

    ev.status = updated_chain_ev.status
    vlog = VerificationLog(
        evidence_id=ev.evidence_id,
        verified_by_id=user.id,
        mode=mode,
        ciphertext_intact=ciphertext_intact,
        plaintext_intact=plaintext_intact,
        overall_result=overall_result,
        expected_sha256=expected_onchain_sha,
        computed_sha256=computed_plaintext_sha,
        expected_ciphertext_sha256=ev.ciphertext_sha256,
        computed_ciphertext_sha256=computed_ciphertext_sha,
        failure_reason=failure_reason,
        tx_hash=receipt.tx_hash,
        block_number=receipt.block_number,
    )
    db.add(vlog)
    db.add(
        CustodyEvent(
            evidence_id=ev.evidence_id,
            action="VERIFIED_INTACT" if overall_intact else "VERIFIED_TAMPERED",
            from_user_id=user.id,
            to_user_id=ev.current_custodian_id,
            note=failure_reason or "SHA-256 and AES-GCM integrity checks passed",
            tx_hash=receipt.tx_hash,
            block_number=receipt.block_number,
            event_timestamp=receipt.timestamp,
        )
    )
    record_access_log(
        db,
        action="VERIFY",
        user_id=user.id,
        evidence_id=ev.evidence_id,
        details={"result": overall_result, "tx_hash": receipt.tx_hash},
    )
    db.commit()

    return (
        jsonify(
            {
                "verification": {
                    "id": vlog.id,
                    "evidence_id": ev.evidence_id,
                    "mode": mode,
                    "result": overall_result,
                    "ciphertext_intact": ciphertext_intact,
                    "plaintext_intact": plaintext_intact,
                    "expected_sha256": expected_onchain_sha,
                    "computed_sha256": computed_plaintext_sha,
                    "expected_ciphertext_sha256": ev.ciphertext_sha256,
                    "computed_ciphertext_sha256": computed_ciphertext_sha,
                    "failure_reason": failure_reason,
                    "status": ev.status.value,
                    "tx_hash": receipt.tx_hash,
                    "block_number": receipt.block_number,
                    "verified_at": vlog.created_at.isoformat(),
                }
            }
        ),
        200,
    )


@evidence_bp.post("/<evidence_id>/present")
@roles_required(UserRole.COURT)
def mark_presented(evidence_id: str):
    """Mark Verified evidence as Presented in court (Court role only)."""
    user = get_current_user()
    db = get_db()
    ev = _get_visible_evidence(db, user, evidence_id)
    if ev.status != EvidenceStatus.VERIFIED:
        raise APIError(409, "INVALID_STATUS", "Evidence must be Verified before marking Presented.")

    payload = ActionNoteRequest.model_validate(request.get_json(silent=True) or {})
    chain = _chain_client()
    try:
        receipt = chain.mark_presented(
            actor_role=user.role,
            actor_wallet=user.wallet_address,
            evidence_id=ev.evidence_id,
            note=payload.note or "Presented in court proceedings",
        )
    except BlockchainError as exc:
        raise APIError(502, "CHAIN_WRITE_FAILED", f"Chain presentation failed: {exc}") from exc

    ev.status = EvidenceStatus.PRESENTED
    db.add(
        CustodyEvent(
            evidence_id=ev.evidence_id,
            action="MARKED_PRESENTED",
            from_user_id=user.id,
            to_user_id=ev.current_custodian_id,
            note=payload.note or "Presented in court proceedings",
            tx_hash=receipt.tx_hash,
            block_number=receipt.block_number,
            event_timestamp=receipt.timestamp,
        )
    )
    record_access_log(db, action="MARK_PRESENTED", user_id=user.id, evidence_id=ev.evidence_id)
    db.commit()
    db.refresh(ev)
    return jsonify({"evidence": _serialize_evidence(ev), "tx_hash": receipt.tx_hash}), 200


@evidence_bp.post("/<evidence_id>/archive")
@roles_required(UserRole.ADMIN)
def archive_evidence(evidence_id: str):
    """Archive Presented evidence (Admin only, terminal state)."""
    user = get_current_user()
    db = get_db()
    ev = _get_evidence_or_404(db, evidence_id)
    if ev.status != EvidenceStatus.PRESENTED:
        raise APIError(409, "INVALID_STATUS", "Evidence must be Presented before archival.")

    payload = ActionNoteRequest.model_validate(request.get_json(silent=True) or {})
    chain = _chain_client()
    try:
        receipt = chain.archive(
            actor_role=user.role,
            actor_wallet=user.wallet_address,
            evidence_id=ev.evidence_id,
            note=payload.note or "Archived after court proceedings",
        )
    except BlockchainError as exc:
        raise APIError(502, "CHAIN_WRITE_FAILED", f"Chain archival failed: {exc}") from exc

    ev.status = EvidenceStatus.ARCHIVED
    db.add(
        CustodyEvent(
            evidence_id=ev.evidence_id,
            action="ARCHIVED",
            from_user_id=user.id,
            to_user_id=ev.current_custodian_id,
            note=payload.note or "Archived after court proceedings",
            tx_hash=receipt.tx_hash,
            block_number=receipt.block_number,
            event_timestamp=receipt.timestamp,
        )
    )
    record_access_log(db, action="ARCHIVE", user_id=user.id, evidence_id=ev.evidence_id)
    db.commit()
    db.refresh(ev)
    return jsonify({"evidence": _serialize_evidence(ev), "tx_hash": receipt.tx_hash}), 200
