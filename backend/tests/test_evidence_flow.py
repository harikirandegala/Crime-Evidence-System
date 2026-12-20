"""End-to-end API tests for evidence lifecycle, RBAC matrix, tamper detection, and rollback."""

from __future__ import annotations

import io
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy import select

from app.blockchain.client import BlockchainError, ChainReceipt, OnChainEvidence
from app.extensions import session_scope
from app.models import AccessLog, CustodyEvent, Evidence, EvidenceStatus, UserRole
from tests.conftest import login_as


@dataclass
class _MockChainRecord:
    evidence_id: str
    sha256_hash: str
    storage_id: str
    metadata_uri: str
    metadata_hash: str
    current_custodian: str
    pending_custodian: str
    status: EvidenceStatus
    pre_transit_status: EvidenceStatus
    created_at: datetime


class InMemoryChainClient:
    """Deterministic in-memory stand-in for EvidenceRegistry.sol during unit/API tests."""

    def __init__(self, fail_on_register: bool = False) -> None:
        self.fail_on_register = fail_on_register
        self.records: dict[str, _MockChainRecord] = {}
        self.tx_counter = 0

    def _next_receipt(self, intact: bool | None = None) -> ChainReceipt:
        self.tx_counter += 1
        return ChainReceipt(
            tx_hash=f"0x{self.tx_counter:064x}",
            block_number=100 + self.tx_counter,
            timestamp=datetime.now(UTC),
            intact=intact,
        )

    def resolve_address(self, role: UserRole, wallet_address: str | None = None) -> str:
        if wallet_address:
            return wallet_address
        return f"0x{role.value.encode().hex().ljust(40, '0')[:40]}"

    def register_evidence(
        self,
        *,
        actor_role: UserRole,
        actor_wallet: str | None,
        evidence_id: str,
        plaintext_sha256: str,
        storage_id: str,
        metadata_uri: str,
        metadata_hash: str,
        note: str,
    ) -> ChainReceipt:
        if self.fail_on_register:
            raise BlockchainError("Simulated Hardhat RPC failure")
        addr = self.resolve_address(actor_role, actor_wallet)
        now = datetime.now(UTC)
        self.records[evidence_id] = _MockChainRecord(
            evidence_id=evidence_id,
            sha256_hash=plaintext_sha256,
            storage_id=storage_id,
            metadata_uri=metadata_uri,
            metadata_hash=metadata_hash,
            current_custodian=addr,
            pending_custodian="0x" + "0" * 40,
            status=EvidenceStatus.IN_CUSTODY,
            pre_transit_status=EvidenceStatus.IN_CUSTODY,
            created_at=now,
        )
        return self._next_receipt()

    def request_transfer(
        self,
        *,
        actor_role: UserRole,
        actor_wallet: str | None,
        evidence_id: str,
        to_address: str,
        note: str,
    ) -> ChainReceipt:
        rec = self.records[evidence_id]
        rec.pre_transit_status = rec.status
        rec.status = EvidenceStatus.IN_TRANSIT
        rec.pending_custodian = to_address
        return self._next_receipt()

    def accept_transfer(
        self, *, actor_role: UserRole, actor_wallet: str | None, evidence_id: str, note: str
    ) -> ChainReceipt:
        rec = self.records[evidence_id]
        rec.current_custodian = self.resolve_address(actor_role, actor_wallet)
        rec.pending_custodian = "0x" + "0" * 40
        rec.status = EvidenceStatus.IN_CUSTODY
        return self._next_receipt()

    def reject_transfer(
        self, *, actor_role: UserRole, actor_wallet: str | None, evidence_id: str, note: str
    ) -> ChainReceipt:
        rec = self.records[evidence_id]
        rec.pending_custodian = "0x" + "0" * 40
        rec.status = rec.pre_transit_status
        return self._next_receipt()

    def mark_under_analysis(
        self, *, actor_role: UserRole, actor_wallet: str | None, evidence_id: str, note: str
    ) -> ChainReceipt:
        self.records[evidence_id].status = EvidenceStatus.UNDER_ANALYSIS
        return self._next_receipt()

    def complete_analysis(
        self, *, actor_role: UserRole, actor_wallet: str | None, evidence_id: str, note: str
    ) -> ChainReceipt:
        self.records[evidence_id].status = EvidenceStatus.IN_CUSTODY
        return self._next_receipt()

    def verify_hash(
        self,
        *,
        actor_role: UserRole,
        actor_wallet: str | None,
        evidence_id: str,
        candidate_sha256: str,
    ) -> ChainReceipt:
        rec = self.records[evidence_id]
        intact = rec.sha256_hash.lower() == candidate_sha256.lower()
        if intact:
            if rec.status == EvidenceStatus.IN_CUSTODY:
                rec.status = EvidenceStatus.VERIFIED
        else:
            rec.status = EvidenceStatus.TAMPERED
        return self._next_receipt(intact=intact)

    def mark_presented(
        self, *, actor_role: UserRole, actor_wallet: str | None, evidence_id: str, note: str
    ) -> ChainReceipt:
        self.records[evidence_id].status = EvidenceStatus.PRESENTED
        return self._next_receipt()

    def archive(
        self, *, actor_role: UserRole, actor_wallet: str | None, evidence_id: str, note: str
    ) -> ChainReceipt:
        self.records[evidence_id].status = EvidenceStatus.ARCHIVED
        return self._next_receipt()

    def get_evidence(self, evidence_id: str) -> OnChainEvidence:
        rec = self.records[evidence_id]
        return OnChainEvidence(
            evidence_id=rec.evidence_id,
            sha256_hash=rec.sha256_hash,
            storage_id=rec.storage_id,
            metadata_uri=rec.metadata_uri,
            metadata_hash=rec.metadata_hash,
            current_custodian=rec.current_custodian,
            pending_custodian=rec.pending_custodian,
            status=rec.status,
            created_at=rec.created_at,
        )


def _upload_sample(client: FlaskClient, headers: dict[str, str], evidence_id: str = "EVD-TEST-001"):
    return client.post(
        "/api/v1/evidence",
        headers={**headers, "Idempotency-Key": f"idem-{evidence_id}"},
        data={
            "evidence_id": evidence_id,
            "case_ref": "FIR-2026-999",
            "title": "Test CCTV Clip",
            "description": "Recorded entrance feed",
            "evidence_type": "cctv",
            "collection_location": "Main Gate",
            "file": (io.BytesIO(b"\x00\x00\x00\x18ftypmp42\x00\x00video-frame-bytes"), "gate.mp4"),
        },
        content_type="multipart/form-data",
    )


def test_full_custody_analysis_verify_present_archive_flow(app: Flask, client: FlaskClient):
    app.extensions["blockchain_client"] = InMemoryChainClient()

    police_hdr = login_as(client, "police1", "PolicePass123!")
    forensic_hdr = login_as(client, "forensic1", "ForensicPass123!")
    court_hdr = login_as(client, "court1", "CourtPass123!")
    admin_hdr = login_as(client, "admin", "AdminPass123!")

    # Register + idempotent replay
    reg = _upload_sample(client, police_hdr, "EVD-TEST-001")
    assert reg.status_code == 201
    ev = reg.get_json()["evidence"]
    assert ev["status"] == "InCustody"
    assert len(ev["plaintext_sha256"]) == 64
    assert ev["tx_hash"].startswith("0x")

    replay = _upload_sample(client, police_hdr, "EVD-TEST-001")
    assert replay.status_code == 200
    assert replay.get_json()["idempotent"] is True

    # Lookup custodian IDs
    custodians = client.get("/api/v1/users/custodians", headers=police_hdr).get_json()["custodians"]
    forensic_id = next(c["id"] for c in custodians if c["username"] == "forensic1")
    court_id = next(c["id"] for c in custodians if c["username"] == "court1")

    # Transfer Police -> Forensic (reject once, then accept)
    t1 = client.post(
        "/api/v1/evidence/EVD-TEST-001/transfer",
        headers=police_hdr,
        json={"to_user_id": forensic_id, "note": "Lab check"},
    )
    assert t1.status_code == 200
    assert t1.get_json()["evidence"]["status"] == "InTransit"

    rej = client.post(
        "/api/v1/evidence/EVD-TEST-001/transfer/reject",
        headers=forensic_hdr,
        json={"note": "Resend with seal"},
    )
    assert rej.status_code == 200
    assert rej.get_json()["evidence"]["status"] == "InCustody"

    client.post(
        "/api/v1/evidence/EVD-TEST-001/transfer",
        headers=police_hdr,
        json={"to_user_id": forensic_id, "note": "Resent"},
    )
    acc = client.post(
        "/api/v1/evidence/EVD-TEST-001/transfer/accept",
        headers=forensic_hdr,
        json={"note": "Accepted"},
    )
    assert acc.status_code == 200
    assert acc.get_json()["evidence"]["status"] == "InCustody"

    # Forensic downloads encrypted evidence
    dl = client.get("/api/v1/evidence/EVD-TEST-001/download", headers=forensic_hdr)
    assert dl.status_code == 200
    assert dl.data.endswith(b"video-frame-bytes")

    # Forensic analysis start & complete with PDF report
    assert (
        client.post(
            "/api/v1/evidence/EVD-TEST-001/analysis/start",
            headers=forensic_hdr,
            json={"note": "Examining frames"},
        ).status_code
        == 200
    )
    comp = client.post(
        "/api/v1/evidence/EVD-TEST-001/analysis/complete",
        headers=forensic_hdr,
        data={
            "note": "Frames authentic",
            "report_file": (io.BytesIO(b"%PDF-1.4\nForensic Lab findings\n"), "fsl_report.pdf"),
        },
        content_type="multipart/form-data",
    )
    assert comp.status_code == 200
    assert comp.get_json()["evidence"]["status"] == "InCustody"

    # Transfer to Court -> Accept -> Verify -> Present -> Archive
    client.post(
        "/api/v1/evidence/EVD-TEST-001/transfer",
        headers=forensic_hdr,
        json={"to_user_id": court_id, "note": "For court"},
    )
    client.post(
        "/api/v1/evidence/EVD-TEST-001/transfer/accept",
        headers=court_hdr,
        json={"note": "Court received"},
    )
    ver = client.post("/api/v1/evidence/EVD-TEST-001/verify", headers=court_hdr)
    assert ver.status_code == 200
    v_data = ver.get_json()["verification"]
    assert v_data["result"] == "INTACT"
    assert v_data["ciphertext_intact"] is True
    assert v_data["plaintext_intact"] is True
    assert v_data["status"] == "Verified"

    pres = client.post(
        "/api/v1/evidence/EVD-TEST-001/present",
        headers=court_hdr,
        json={"note": "Exhibit A"},
    )
    assert pres.status_code == 200
    assert pres.get_json()["evidence"]["status"] == "Presented"

    arch = client.post(
        "/api/v1/evidence/EVD-TEST-001/archive",
        headers=admin_hdr,
        json={"note": "Case closed"},
    )
    assert arch.status_code == 200
    assert arch.get_json()["evidence"]["status"] == "Archived"

    # Timeline & Audit check
    hist = client.get("/api/v1/evidence/EVD-TEST-001/history", headers=admin_hdr).get_json()
    assert len(hist["custody_events"]) == 12
    assert len(hist["forensic_reports"]) == 1
    assert len(hist["verification_logs"]) == 1
    assert len(hist["access_logs"]) >= 1

    # Download attached forensic report
    rep_id = hist["forensic_reports"][0]["id"]
    rep_dl = client.get(
        f"/api/v1/evidence/EVD-TEST-001/forensic-reports/{rep_id}/download",
        headers=court_hdr,
    )
    assert rep_dl.status_code == 200
    assert b"Forensic Lab findings" in rep_dl.data


def test_atomic_rollback_on_chain_failure(app: Flask, client: FlaskClient):
    app.extensions["blockchain_client"] = InMemoryChainClient(fail_on_register=True)
    police_hdr = login_as(client, "police1", "PolicePass123!")

    resp = _upload_sample(client, police_hdr, "EVD-FAIL-001")
    assert resp.status_code == 502
    assert resp.get_json()["error"]["code"] == "CHAIN_WRITE_FAILED"

    # Zero DB records left behind
    with session_scope(app) as db:
        assert db.scalar(select(Evidence).where(Evidence.evidence_id == "EVD-FAIL-001")) is None
        assert (
            db.scalar(select(CustodyEvent).where(CustodyEvent.evidence_id == "EVD-FAIL-001"))
            is None
        )

    # Zero orphan encrypted files left in storage
    storage_dir = Path(app.config["LOCAL_STORAGE_PATH"])
    assert list(storage_dir.glob("*.enc")) == []


def test_tamper_demo_and_candidate_file_tamper_detection(app: Flask, client: FlaskClient):
    app.extensions["blockchain_client"] = InMemoryChainClient()
    police_hdr = login_as(client, "police1", "PolicePass123!")
    forensic_hdr = login_as(client, "forensic1", "ForensicPass123!")
    court_hdr = login_as(client, "court1", "CourtPass123!")

    _upload_sample(client, police_hdr, "EVD-TAMPER-001")
    custodians = client.get("/api/v1/users/custodians", headers=police_hdr).get_json()["custodians"]
    forensic_id = next(c["id"] for c in custodians if c["username"] == "forensic1")
    client.post(
        "/api/v1/evidence/EVD-TAMPER-001/transfer",
        headers=police_hdr,
        json={"to_user_id": forensic_id},
    )
    client.post("/api/v1/evidence/EVD-TAMPER-001/transfer/accept", headers=forensic_hdr, json={})

    # Candidate file mismatch detected
    bad_cand = client.post(
        "/api/v1/evidence/EVD-TAMPER-001/verify",
        headers=forensic_hdr,
        data={"file": (io.BytesIO(b"wrong-candidate-bytes"), "wrong.bin")},
        content_type="multipart/form-data",
    )
    assert bad_cand.status_code == 200
    assert bad_cand.get_json()["verification"]["result"] == "TAMPERED"
    assert bad_cand.get_json()["verification"]["ciphertext_intact"] is True
    assert bad_cand.get_json()["verification"]["plaintext_intact"] is False

    # Now test live storage byte-flip Tamper Demo on a fresh item
    _upload_sample(client, police_hdr, "EVD-TAMPER-002")
    client.post(
        "/api/v1/evidence/EVD-TAMPER-002/transfer",
        headers=police_hdr,
        json={"to_user_id": forensic_id},
    )
    client.post("/api/v1/evidence/EVD-TAMPER-002/transfer/accept", headers=forensic_hdr, json={})

    # Guarded when DEMO_MODE=false
    app.config["DEMO_MODE"] = False
    assert (
        client.post("/api/v1/demo/tamper/EVD-TAMPER-002", headers=forensic_hdr).status_code == 403
    )

    app.config["DEMO_MODE"] = True
    tamper = client.post("/api/v1/demo/tamper/EVD-TAMPER-002", headers=forensic_hdr)
    assert tamper.status_code == 200

    ver = client.post("/api/v1/evidence/EVD-TAMPER-002/verify", headers=forensic_hdr)
    assert ver.status_code == 200
    v_json = ver.get_json()["verification"]
    assert v_json["result"] == "TAMPERED"
    assert v_json["ciphertext_intact"] is False
    assert v_json["plaintext_intact"] is False
    assert v_json["status"] == "Tampered"

    # Court cannot verify evidence not submitted to court (403);
    # Forensic (custodian) cannot re-verify terminal Tampered state (409)
    assert (
        client.post("/api/v1/evidence/EVD-TAMPER-002/verify", headers=court_hdr).status_code == 403
    )
    assert (
        client.post("/api/v1/evidence/EVD-TAMPER-002/verify", headers=forensic_hdr).status_code
        == 409
    )


def test_rbac_matrix_enforcement_across_all_roles(app: Flask, client: FlaskClient):
    app.extensions["blockchain_client"] = InMemoryChainClient()

    tokens = {
        "police": login_as(client, "police1", "PolicePass123!"),
        "investigator": login_as(client, "investigator1", "InvestPass123!"),
        "forensic": login_as(client, "forensic1", "ForensicPass123!"),
        "court": login_as(client, "court1", "CourtPass123!"),
        "admin": login_as(client, "admin", "AdminPass123!"),
    }

    # Register permission: only police & investigator
    for role in ("forensic", "court", "admin"):
        assert _upload_sample(client, tokens[role], f"EVD-DENY-{role}").status_code == 403

    # Police registers valid item
    assert _upload_sample(client, tokens["police"], "EVD-RBAC-001").status_code == 201

    # Admin cannot download raw evidence
    assert (
        client.get("/api/v1/evidence/EVD-RBAC-001/download", headers=tokens["admin"]).status_code
        == 403
    )

    # Only admin and investigator (scoped) can query /audit
    for role in ("police", "forensic", "court"):
        assert client.get("/api/v1/audit", headers=tokens[role]).status_code == 403
    assert client.get("/api/v1/audit", headers=tokens["admin"]).status_code == 200
    assert client.get("/api/v1/audit", headers=tokens["investigator"]).status_code == 200

    # Non-forensic cannot start analysis; non-court cannot present; non-admin cannot archive
    for role in ("police", "investigator", "court", "admin"):
        assert (
            client.post(
                "/api/v1/evidence/EVD-RBAC-001/analysis/start", headers=tokens[role]
            ).status_code
            == 403
        )
    for role in ("police", "investigator", "forensic", "admin"):
        assert (
            client.post("/api/v1/evidence/EVD-RBAC-001/present", headers=tokens[role]).status_code
            == 403
        )
    for role in ("police", "investigator", "forensic", "court"):
        assert (
            client.post("/api/v1/evidence/EVD-RBAC-001/archive", headers=tokens[role]).status_code
            == 403
        )

    # Police, investigator, admin cannot verifyHash
    for role in ("police", "investigator", "admin"):
        assert (
            client.post("/api/v1/evidence/EVD-RBAC-001/verify", headers=tokens[role]).status_code
            == 403
        )

    # Verify audit logs recorded actions
    with session_scope(app) as db:
        actions = {row.action for row in db.scalars(select(AccessLog)).all()}
        assert "REGISTER" in actions
        assert "LOGIN" in actions
