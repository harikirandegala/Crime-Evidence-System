"""Shared idempotent demo data seeder used by `scripts/seed.py` and optional Render startup."""

from __future__ import annotations

import json
import logging
import time
import uuid
from datetime import UTC, datetime

from flask import Flask
from sqlalchemy import select

from app.blockchain.client import BlockchainClient
from app.crypto.aes_gcm import encrypt_bytes
from app.crypto.hashing import sha256_bytes
from app.extensions import Base, session_scope
from app.models import (
    CustodyEvent,
    Evidence,
    EvidenceStatus,
    EvidenceType,
    ForensicReport,
    User,
    UserRole,
    VerificationLog,
)
from app.security.passwords import hash_password
from app.storage.base import StorageProvider

logger = logging.getLogger(__name__)

DEMO_USERS = [
    {
        "username": "admin",
        "email": "admin@demo.evidence.local",
        "full_name": "System Administrator",
        "badge_or_dept_id": "ADM-001",
        "role": UserRole.ADMIN,
        "wallet_address": "0xf39Fd6e51aad88F6F4ce6aB8827279cffFb92266",
        "password": "DemoAdmin!2026",
    },
    {
        "username": "police1",
        "email": "police1@demo.evidence.local",
        "full_name": "Demo Police Officer",
        "badge_or_dept_id": "POL-104",
        "role": UserRole.POLICE,
        "wallet_address": "0x70997970C51812dc3A010C7d01b50e0d17dc79C8",
        "password": "DemoPolice!2026",
    },
    {
        "username": "investigator1",
        "email": "investigator1@demo.evidence.local",
        "full_name": "Demo Investigation Officer",
        "badge_or_dept_id": "INV-208",
        "role": UserRole.INVESTIGATOR,
        "wallet_address": "0x15d34AAf54267DB7D7c367839AAf71A00a2C6A65",
        "password": "DemoInvest!2026",
    },
    {
        "username": "forensic1",
        "email": "forensic1@demo.evidence.local",
        "full_name": "Demo Forensic Expert (FSL)",
        "badge_or_dept_id": "FSL-LAB-302",
        "role": UserRole.FORENSIC,
        "wallet_address": "0x3C44CdDdB6a900fa2b585dd299e03d12FA4293BC",
        "password": "DemoForensic!2026",
    },
    {
        "username": "court1",
        "email": "court1@demo.evidence.local",
        "full_name": "Demo Court Judge",
        "badge_or_dept_id": "DIST-CRT-01",
        "role": UserRole.COURT,
        "wallet_address": "0x90F79bf6EB2c4f870365E785982E1f101E93b906",
        "password": "DemoCourt!2026",
    },
]


def _register_item(
    db,
    chain: BlockchainClient,
    storage: StorageProvider,
    master_key: str,
    *,
    evidence_id: str,
    case_ref: str,
    title: str,
    description: str,
    evidence_type: EvidenceType,
    location: str,
    filename: str,
    content_type: str,
    payload_bytes: bytes,
    actor: User,
) -> Evidence:
    pt_sha = sha256_bytes(payload_bytes)
    enc = encrypt_bytes(payload_bytes, master_key, evidence_id)
    ct_sha = sha256_bytes(enc)
    now = datetime.now(UTC)
    meta_hash = sha256_bytes(
        json.dumps(
            {
                "evidence_id": evidence_id,
                "case_ref": case_ref,
                "evidence_type": evidence_type.value,
                "plaintext_sha256": pt_sha,
            },
            sort_keys=True,
        ).encode("utf-8")
    )
    storage_id = storage.save(f"{evidence_id}_{uuid.uuid4().hex[:6]}.enc", enc)
    receipt = chain.register_evidence(
        actor_role=actor.role,
        actor_wallet=actor.wallet_address,
        evidence_id=evidence_id,
        plaintext_sha256=pt_sha,
        storage_id=storage_id,
        metadata_uri=f"meta://{evidence_id}",
        metadata_hash=meta_hash,
        note="Seeded collection and registration",
    )
    ev = Evidence(
        evidence_id=evidence_id,
        case_ref=case_ref,
        title=title,
        description=description,
        evidence_type=evidence_type,
        collection_location=location,
        collected_at=now,
        original_filename=filename,
        content_type=content_type,
        file_size_bytes=len(payload_bytes),
        plaintext_sha256=pt_sha,
        ciphertext_sha256=ct_sha,
        storage_provider=storage.provider_name,
        storage_id=storage_id,
        metadata_uri=f"meta://{evidence_id}",
        metadata_hash=meta_hash,
        status=EvidenceStatus.IN_CUSTODY,
        registered_by_id=actor.id,
        current_custodian_id=actor.id,
        tx_hash=receipt.tx_hash,
        block_number=receipt.block_number,
    )
    db.add(ev)
    db.flush()
    db.add(
        CustodyEvent(
            evidence_id=evidence_id,
            action="COLLECTED_AND_REGISTERED",
            from_user_id=None,
            to_user_id=actor.id,
            note="Seeded collection and registration",
            tx_hash=receipt.tx_hash,
            block_number=receipt.block_number,
            event_timestamp=receipt.timestamp,
        )
    )
    return ev


def seed_demo_data(app: Flask, *, skip_evidence: bool = False) -> str:
    """Seed 5 demo users and optionally 5 sample evidence items across statuses."""
    if not app.config.get("DEMO_MODE", False):
        raise RuntimeError("Refusing to seed demo credentials when DEMO_MODE=false.")

    Base.metadata.create_all(bind=app.extensions["db_engine"])
    chain: BlockchainClient = app.extensions["blockchain_client"]
    storage: StorageProvider = app.extensions["storage_provider"]
    master_key: str = app.config["AES_MASTER_KEY"]

    with session_scope(app) as db:
        users_by_name: dict[str, User] = {}
        for spec in DEMO_USERS:
            existing = db.scalar(select(User).where(User.username == spec["username"]))
            if existing is None:
                user = User(
                    username=spec["username"],
                    email=spec["email"],
                    full_name=spec["full_name"],
                    badge_or_dept_id=spec["badge_or_dept_id"],
                    role=spec["role"],
                    wallet_address=spec["wallet_address"],
                    password_hash=hash_password(spec["password"]),
                    is_active=True,
                )
                db.add(user)
                db.flush()
                users_by_name[spec["username"]] = user
            else:
                users_by_name[spec["username"]] = existing

        if skip_evidence:
            return "Seeded 5 demo user accounts (skipped sample evidence)."

        if db.scalar(select(Evidence.id).limit(1)) is not None:
            return "Evidence table already populated; skipping sample evidence creation."

        police = users_by_name["police1"]
        investigator = users_by_name["investigator1"]
        forensic = users_by_name["forensic1"]
        court = users_by_name["court1"]
        admin = users_by_name["admin"]

        # 1. InCustody
        _register_item(
            db,
            chain,
            storage,
            master_key,
            evidence_id="EVD-2026-0001",
            case_ref="FIR-2026-101",
            title="Junction CCTV Camera #4 Recording",
            description="MP4 clip extracted from Metro Sector 1 junction traffic pole.",
            evidence_type=EvidenceType.CCTV,
            location="Metro Sector 1 Junction",
            filename="junction_cam4.txt",
            content_type="text/plain",
            payload_bytes=b"Simulated CCTV MP4 telemetry frame sequence #101\n",
            actor=police,
        )

        # 2. InTransit
        ev2 = _register_item(
            db,
            chain,
            storage,
            master_key,
            evidence_id="EVD-2026-0002",
            case_ref="FIR-2026-102",
            title="Crime Scene Entrance Photograph",
            description="High-resolution photograph of forced entry lock.",
            evidence_type=EvidenceType.IMAGE,
            location="Metro Sector 3 Precinct",
            filename="door_lock_photo.txt",
            content_type="text/plain",
            payload_bytes=b"Simulated RAW scene photo sensor payload #102\n",
            actor=investigator,
        )
        r2 = chain.request_transfer(
            actor_role=investigator.role,
            actor_wallet=investigator.wallet_address,
            evidence_id=ev2.evidence_id,
            to_address=forensic.wallet_address,
            note="Dispatching to FSL for toolmark comparison",
        )
        ev2.status = EvidenceStatus.IN_TRANSIT
        ev2.pending_custodian_id = forensic.id
        db.add(
            CustodyEvent(
                evidence_id=ev2.evidence_id,
                action="TRANSFER_REQUESTED",
                from_user_id=investigator.id,
                to_user_id=forensic.id,
                note="Dispatching to FSL for toolmark comparison",
                tx_hash=r2.tx_hash,
                block_number=r2.block_number,
                event_timestamp=r2.timestamp,
            )
        )

        # 3. UnderAnalysis
        ev3 = _register_item(
            db,
            chain,
            storage,
            master_key,
            evidence_id="EVD-2026-0003",
            case_ref="FIR-2026-103",
            title="Recovered 911 Emergency Call Audio",
            description="Digital audio recording from dispatch archive.",
            evidence_type=EvidenceType.AUDIO,
            location="Control Room Server #2",
            filename="dispatch_audio.txt",
            content_type="text/plain",
            payload_bytes=b"Simulated PCM audio waveform sample #103\n",
            actor=police,
        )
        r3_req = chain.request_transfer(
            actor_role=police.role,
            actor_wallet=police.wallet_address,
            evidence_id=ev3.evidence_id,
            to_address=forensic.wallet_address,
            note="Voice spectrography requested",
        )
        r3_acc = chain.accept_transfer(
            actor_role=forensic.role,
            actor_wallet=forensic.wallet_address,
            evidence_id=ev3.evidence_id,
            note="Received in FSL Audio Unit",
        )
        r3_ana = chain.mark_under_analysis(
            actor_role=forensic.role,
            actor_wallet=forensic.wallet_address,
            evidence_id=ev3.evidence_id,
            note="Spectrogram extraction in progress",
        )
        ev3.current_custodian_id = forensic.id
        ev3.status = EvidenceStatus.UNDER_ANALYSIS
        for act, f_u, t_u, note, rec in [
            ("TRANSFER_REQUESTED", police.id, forensic.id, "Voice spectrography requested", r3_req),
            ("TRANSFER_ACCEPTED", police.id, forensic.id, "Received in FSL Audio Unit", r3_acc),
            (
                "ANALYSIS_STARTED",
                forensic.id,
                forensic.id,
                "Spectrogram extraction in progress",
                r3_ana,
            ),
        ]:
            db.add(
                CustodyEvent(
                    evidence_id=ev3.evidence_id,
                    action=act,
                    from_user_id=f_u,
                    to_user_id=t_u,
                    note=note,
                    tx_hash=rec.tx_hash,
                    block_number=rec.block_number,
                    event_timestamp=rec.timestamp,
                )
            )

        # 4. Verified
        ev4_bytes = b"%PDF-1.4\n1 0 obj << /Title (Witness Statement) >> endobj\n"
        ev4 = _register_item(
            db,
            chain,
            storage,
            master_key,
            evidence_id="EVD-2026-0004",
            case_ref="FIR-2026-104",
            title="Signed Seizure Panchnama Document",
            description="Scanned PDF of seizure panchnama signed by witnesses.",
            evidence_type=EvidenceType.DOCUMENT,
            location="Central District Police Station",
            filename="panchnama_104.pdf",
            content_type="application/pdf",
            payload_bytes=ev4_bytes,
            actor=police,
        )
        r4_req = chain.request_transfer(
            actor_role=police.role,
            actor_wallet=police.wallet_address,
            evidence_id=ev4.evidence_id,
            to_address=court.wallet_address,
            note="Submitted for judicial inspection",
        )
        r4_acc = chain.accept_transfer(
            actor_role=court.role,
            actor_wallet=court.wallet_address,
            evidence_id=ev4.evidence_id,
            note="Received by Court Clerk",
        )
        r4_ver = chain.verify_hash(
            actor_role=court.role,
            actor_wallet=court.wallet_address,
            evidence_id=ev4.evidence_id,
            candidate_sha256=ev4.plaintext_sha256,
        )
        ev4.current_custodian_id = court.id
        ev4.status = EvidenceStatus.VERIFIED
        for act, f_u, t_u, note, rec in [
            (
                "TRANSFER_REQUESTED",
                police.id,
                court.id,
                "Submitted for judicial inspection",
                r4_req,
            ),
            ("TRANSFER_ACCEPTED", police.id, court.id, "Received by Court Clerk", r4_acc),
            ("VERIFIED_INTACT", court.id, court.id, "SHA-256 matched on-chain hash", r4_ver),
        ]:
            db.add(
                CustodyEvent(
                    evidence_id=ev4.evidence_id,
                    action=act,
                    from_user_id=f_u,
                    to_user_id=t_u,
                    note=note,
                    tx_hash=rec.tx_hash,
                    block_number=rec.block_number,
                    event_timestamp=rec.timestamp,
                )
            )
        db.add(
            VerificationLog(
                evidence_id=ev4.evidence_id,
                verified_by_id=court.id,
                mode="stored",
                ciphertext_intact=True,
                plaintext_intact=True,
                overall_result="INTACT",
                expected_sha256=ev4.plaintext_sha256,
                computed_sha256=ev4.plaintext_sha256,
                expected_ciphertext_sha256=ev4.ciphertext_sha256,
                computed_ciphertext_sha256=ev4.ciphertext_sha256,
                tx_hash=r4_ver.tx_hash,
                block_number=r4_ver.block_number,
            )
        )

        # 5. Archived
        ev5_bytes = b"Forensic disk image sector manifest FIR-2026-105\n"
        ev5 = _register_item(
            db,
            chain,
            storage,
            master_key,
            evidence_id="EVD-2026-0005",
            case_ref="FIR-2026-105",
            title="Suspect Laptop Disk Manifest",
            description="Sector hash manifest extracted from seized SSD.",
            evidence_type=EvidenceType.DOCUMENT,
            location="Regional Cyber Crime Lab",
            filename="ssd_manifest_105.txt",
            content_type="text/plain",
            payload_bytes=ev5_bytes,
            actor=investigator,
        )
        r5_1 = chain.request_transfer(
            actor_role=investigator.role,
            actor_wallet=investigator.wallet_address,
            evidence_id=ev5.evidence_id,
            to_address=forensic.wallet_address,
            note="Digital forensics extraction",
        )
        r5_2 = chain.accept_transfer(
            actor_role=forensic.role,
            actor_wallet=forensic.wallet_address,
            evidence_id=ev5.evidence_id,
            note="Accepted by Cyber Lab",
        )
        r5_3 = chain.mark_under_analysis(
            actor_role=forensic.role,
            actor_wallet=forensic.wallet_address,
            evidence_id=ev5.evidence_id,
            note="Validating manifest checksums",
        )
        rep_bytes = b"%PDF-1.4\nForensic Lab Report for EVD-2026-0005: No anomalies.\n"
        rep_sha = sha256_bytes(rep_bytes)
        rep_enc = encrypt_bytes(rep_bytes, master_key, ev5.evidence_id)
        rep_sid = storage.save(f"{ev5.evidence_id}_report_seed.enc", rep_enc)
        db.add(
            ForensicReport(
                evidence_id=ev5.evidence_id,
                uploaded_by_id=forensic.id,
                original_filename="fsl_report_105.pdf",
                content_type="application/pdf",
                file_size_bytes=len(rep_bytes),
                plaintext_sha256=rep_sha,
                ciphertext_sha256=sha256_bytes(rep_enc),
                storage_provider=storage.provider_name,
                storage_id=rep_sid,
                summary="Manifest verified; report attached.",
            )
        )
        r5_4 = chain.complete_analysis(
            actor_role=forensic.role,
            actor_wallet=forensic.wallet_address,
            evidence_id=ev5.evidence_id,
            note=f"Analysis complete | Report SHA-256: {rep_sha}",
        )
        r5_5 = chain.request_transfer(
            actor_role=forensic.role,
            actor_wallet=forensic.wallet_address,
            evidence_id=ev5.evidence_id,
            to_address=court.wallet_address,
            note="Submitting exhibit with lab report",
        )
        r5_6 = chain.accept_transfer(
            actor_role=court.role,
            actor_wallet=court.wallet_address,
            evidence_id=ev5.evidence_id,
            note="Received by Court",
        )
        r5_7 = chain.verify_hash(
            actor_role=court.role,
            actor_wallet=court.wallet_address,
            evidence_id=ev5.evidence_id,
            candidate_sha256=ev5.plaintext_sha256,
        )
        r5_8 = chain.mark_presented(
            actor_role=court.role,
            actor_wallet=court.wallet_address,
            evidence_id=ev5.evidence_id,
            note="Exhibit E-105 presented in Sessions Court",
        )
        r5_9 = chain.archive(
            actor_role=admin.role,
            actor_wallet=admin.wallet_address,
            evidence_id=ev5.evidence_id,
            note="Judgment pronounced; archived",
        )
        ev5.current_custodian_id = court.id
        ev5.status = EvidenceStatus.ARCHIVED
        for act, f_u, t_u, note, rec in [
            (
                "TRANSFER_REQUESTED",
                investigator.id,
                forensic.id,
                "Digital forensics extraction",
                r5_1,
            ),
            ("TRANSFER_ACCEPTED", investigator.id, forensic.id, "Accepted by Cyber Lab", r5_2),
            ("ANALYSIS_STARTED", forensic.id, forensic.id, "Validating manifest checksums", r5_3),
            ("ANALYSIS_COMPLETED", forensic.id, forensic.id, "Analysis complete", r5_4),
            (
                "TRANSFER_REQUESTED",
                forensic.id,
                court.id,
                "Submitting exhibit with lab report",
                r5_5,
            ),
            ("TRANSFER_ACCEPTED", forensic.id, court.id, "Received by Court", r5_6),
            ("VERIFIED_INTACT", court.id, court.id, "SHA-256 matched", r5_7),
            ("MARKED_PRESENTED", court.id, court.id, "Exhibit E-105 presented", r5_8),
            ("ARCHIVED", admin.id, court.id, "Judgment pronounced; archived", r5_9),
        ]:
            db.add(
                CustodyEvent(
                    evidence_id=ev5.evidence_id,
                    action=act,
                    from_user_id=f_u,
                    to_user_id=t_u,
                    note=note,
                    tx_hash=rec.tx_hash,
                    block_number=rec.block_number,
                    event_timestamp=rec.timestamp,
                )
            )

        return "Seeded 5 demo users and 5 sample evidence items on-chain + DB."


def auto_seed_if_enabled(app: Flask) -> None:
    """When AUTO_SEED=true and DEMO_MODE=true, seed users (and sample items if chain is up)."""
    if not (app.config.get("DEMO_MODE") and app.config.get("AUTO_SEED")):
        return

    with session_scope(app) as db:
        has_users = db.scalar(select(User.id).limit(1)) is not None
        has_evidence = db.scalar(select(Evidence.id).limit(1)) is not None
    if has_users and has_evidence:
        return

    chain: BlockchainClient = app.extensions["blockchain_client"]
    chain_ready = False
    for _ in range(12):
        ok, _ = chain.health_check()
        if ok:
            chain_ready = True
            break
        time.sleep(2)

    if has_users and not chain_ready:
        return

    try:
        msg = seed_demo_data(app, skip_evidence=not chain_ready)
        logger.info("AUTO_SEED: %s", msg)
    except Exception as exc:
        logger.warning("AUTO_SEED skipped due to error: %s", exc)
