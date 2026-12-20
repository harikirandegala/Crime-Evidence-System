"""Tests for PDF/CSV investigation reports, health check, OpenAPI /docs, and reconcile."""

from __future__ import annotations

import io
import sys
from pathlib import Path

from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy import select

from app.extensions import session_scope
from app.models import Evidence, EvidenceStatus
from tests.conftest import login_as
from tests.test_evidence_flow import InMemoryChainClient, _upload_sample

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from scripts.reconcile import reconcile_db_and_chain  # noqa: E402


class ReconcilableChainClient(InMemoryChainClient):
    """Extends InMemoryChainClient with enumeration and health methods."""

    def __init__(self) -> None:
        super().__init__()
        self.events: dict[str, list[str]] = {}

    def register_evidence(self, **kwargs):
        res = super().register_evidence(**kwargs)
        self.events.setdefault(kwargs["evidence_id"], []).append("COLLECTED_AND_REGISTERED")
        return res

    def get_evidence_count(self) -> int:
        return len(self.records)

    def get_evidence_id_at(self, index: int) -> str:
        return list(self.records.keys())[index]

    def get_custody_history(self, evidence_id: str) -> list[str]:
        return self.events.get(evidence_id, [])

    def health_check(self):
        return True, {
            "connected": True,
            "chain_id": 31337,
            "block_number": 101,
            "contract_address": "0x5FbDB2315678afecb367f032d93F642f64180aa3",
            "contract_deployed": True,
        }


def test_pdf_and_csv_reports_contain_expected_evidence_and_hashes(app: Flask, client: FlaskClient):
    chain = ReconcilableChainClient()
    app.extensions["blockchain_client"] = chain
    police_hdr = login_as(client, "police1", "PolicePass123!")
    forensic_hdr = login_as(client, "forensic1", "ForensicPass123!")
    admin_hdr = login_as(client, "admin", "AdminPass123!")

    reg = _upload_sample(client, police_hdr, "EVD-REP-001")
    assert reg.status_code == 201
    ev = reg.get_json()["evidence"]
    sha = ev["plaintext_sha256"]
    tx = ev["tx_hash"]

    # Transfer and verify so verification report has records
    custodians = client.get("/api/v1/users/custodians", headers=police_hdr).get_json()["custodians"]
    forensic_id = next(c["id"] for c in custodians if c["username"] == "forensic1")
    client.post(
        "/api/v1/evidence/EVD-REP-001/transfer",
        headers=police_hdr,
        json={"to_user_id": forensic_id, "note": "Verify"},
    )
    client.post("/api/v1/evidence/EVD-REP-001/transfer/accept", headers=forensic_hdr, json={})
    client.post("/api/v1/evidence/EVD-REP-001/verify", headers=forensic_hdr)

    # CSV evidence report
    csv_resp = client.get("/api/v1/reports/evidence/EVD-REP-001?format=csv", headers=police_hdr)
    assert csv_resp.status_code == 200
    csv_text = csv_resp.data.decode("utf-8")
    assert "EVD-REP-001" in csv_text
    assert sha in csv_text
    assert tx in csv_text

    # PDF evidence report (uncompressed page stream allows verifying text content)
    pdf_resp = client.get("/api/v1/reports/evidence/EVD-REP-001?format=pdf", headers=police_hdr)
    assert pdf_resp.status_code == 200
    assert pdf_resp.data.startswith(b"%PDF-")
    assert b"EVD-REP-001" in pdf_resp.data
    assert sha.encode("ascii") in pdf_resp.data

    # Verification PDF & CSV
    ver_pdf = client.get(
        "/api/v1/reports/verification/EVD-REP-001?format=pdf", headers=forensic_hdr
    )
    assert ver_pdf.status_code == 200
    assert ver_pdf.data.startswith(b"%PDF-")

    ver_csv = client.get(
        "/api/v1/reports/verification/EVD-REP-001?format=csv", headers=forensic_hdr
    )
    assert ver_csv.status_code == 200
    assert "INTACT" in ver_csv.data.decode("utf-8")

    # Access log CSV & PDF (admin allowed, police forbidden)
    assert (
        client.get("/api/v1/reports/access-log?format=csv", headers=police_hdr).status_code == 403
    )
    acc_csv = client.get("/api/v1/reports/access-log?format=csv", headers=admin_hdr)
    assert acc_csv.status_code == 200
    assert "REPORT_EXPORT" in acc_csv.data.decode("utf-8")

    acc_pdf = client.get("/api/v1/reports/access-log?format=pdf", headers=admin_hdr)
    assert acc_pdf.status_code == 200
    assert acc_pdf.data.startswith(b"%PDF-")

    # Report history endpoint
    hist = client.get("/api/v1/reports/history", headers=admin_hdr)
    assert hist.status_code == 200
    assert len(hist.get_json()["reports"]) >= 2


def test_health_openapi_and_reconcile_drift_detection(app: Flask, client: FlaskClient):
    chain = ReconcilableChainClient()
    app.extensions["blockchain_client"] = chain

    health = client.get("/api/v1/health")
    assert health.status_code == 200
    h_json = health.get_json()
    assert h_json["status"] == "ok"
    assert h_json["components"]["database"]["ok"] is True
    assert h_json["components"]["storage"]["ok"] is True
    assert h_json["components"]["blockchain"]["ok"] is True

    # Swagger OpenAPI UI & spec
    assert client.get("/docs").status_code == 200
    spec = client.get("/apispec.json")
    assert spec.status_code == 200
    assert "/api/v1/health" in spec.get_json()["paths"]

    # Register item and confirm reconcile reports zero drift
    police_hdr = login_as(client, "police1", "PolicePass123!")
    reg = client.post(
        "/api/v1/evidence",
        headers=police_hdr,
        data={
            "evidence_id": "EVD-REC-001",
            "case_ref": "FIR-REC-1",
            "title": "Reconcile Sample",
            "description": "Sample for drift check",
            "evidence_type": "document",
            "collection_location": "Lab",
            "file": (io.BytesIO(b"%PDF-1.4\nReconcile\n"), "rec.pdf"),
        },
        content_type="multipart/form-data",
    )
    assert reg.status_code == 201

    with session_scope(app) as db:
        clean_report = reconcile_db_and_chain(db, chain)
        assert clean_report.is_clean is True

        # Simulate DB drift (status altered directly in DB without chain)
        ev = db.scalar(select(Evidence).where(Evidence.evidence_id == "EVD-REC-001"))
        assert ev is not None
        ev.status = EvidenceStatus.ARCHIVED
        db.flush()

        drift_report = reconcile_db_and_chain(db, chain)
        assert drift_report.is_clean is False
        assert len(drift_report.field_mismatches) == 1
