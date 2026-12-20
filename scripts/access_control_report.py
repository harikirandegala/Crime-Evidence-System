"""Execute and record full Role x Action RBAC matrix verification against Flask + Hardhat."""

from __future__ import annotations

import io
import json
import sys
import uuid
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import create_app  # noqa: E402


def _login(client, username: str, password: str) -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.get_json()
    return {"Authorization": f"Bearer {resp.get_json()['access_token']}"}


def run_access_control_matrix() -> list[dict[str, object]]:
    app = create_app()
    client = app.test_client()

    tokens = {
        "police": _login(client, "police1", "DemoPolice!2026"),
        "investigator": _login(client, "investigator1", "DemoInvest!2026"),
        "forensic": _login(client, "forensic1", "DemoForensic!2026"),
        "court": _login(client, "court1", "DemoCourt!2026"),
        "admin": _login(client, "admin", "DemoAdmin!2026"),
    }

    # Prepare one InCustody item owned by police1, and one Presented item for archive check
    base_eid = f"EVD-RBAC-M-{uuid.uuid4().hex[:6]}"
    reg = client.post(
        "/api/v1/evidence",
        headers=tokens["police"],
        data={
            "evidence_id": base_eid,
            "case_ref": "RBAC-MATRIX",
            "title": "RBAC Test Item",
            "description": "Matrix verification",
            "evidence_type": "document",
            "collection_location": "HQ",
            "file": (io.BytesIO(b"%PDF-1.4\nRBAC test\n"), "rbac.pdf"),
        },
        content_type="multipart/form-data",
    )
    assert reg.status_code == 201

    custodians = client.get("/api/v1/users/custodians", headers=tokens["police"]).get_json()["custodians"]
    forensic_id = next(c["id"] for c in custodians if c["username"] == "forensic1")

    actions = [
        ("Register Evidence (POST /evidence)", {"police", "investigator"}),
        ("Download File (GET /evidence/{id}/download)", {"police", "investigator", "forensic", "court"}),
        ("Request Transfer (POST /transfer)", {"police", "investigator", "forensic"}),
        ("Start Analysis (POST /analysis/start)", {"forensic"}),
        ("Verify Integrity (POST /verify)", {"forensic", "court"}),
        ("Mark Presented (POST /present)", {"court"}),
        ("Archive Evidence (POST /archive)", {"admin"}),
        ("View Full Audit Log (GET /audit)", {"admin", "investigator"}),
        ("Manage Users (GET /users)", {"admin"}),
    ]

    matrix_rows: list[dict[str, object]] = []
    for action_name, allowed_roles in actions:
        for role in ("police", "investigator", "forensic", "court", "admin"):
            hdr = tokens[role]
            expected = "ALLOW" if role in allowed_roles else "DENY (403)"

            if action_name.startswith("Register"):
                r = client.post(
                    "/api/v1/evidence",
                    headers=hdr,
                    data={
                        "evidence_id": f"EVD-R-{role}-{uuid.uuid4().hex[:5]}",
                        "case_ref": "RBAC-REG",
                        "title": "Reg Test",
                        "description": "Reg test",
                        "evidence_type": "document",
                        "collection_location": "HQ",
                        "file": (io.BytesIO(b"%PDF-1.4\nTest\n"), "t.pdf"),
                    },
                    content_type="multipart/form-data",
                )
                actual_allowed = r.status_code in (200, 201)
            elif action_name.startswith("Download"):
                # Note: court/forensic may get 403 due to item visibility OR admin due to role;
                # use seeded EVD-2026-0005 (archived after court+forensic+investigator) or EVD-2026-0004 for court
                target_id = "EVD-2026-0005" if role in {"investigator", "forensic", "court", "admin"} else base_eid
                r = client.get(f"/api/v1/evidence/{target_id}/download", headers=hdr)
                actual_allowed = r.status_code == 200
            elif action_name.startswith("Request Transfer"):
                # Test role gate with item held by role or check 403
                if role == "police":
                    r = client.post(
                        f"/api/v1/evidence/{base_eid}/transfer",
                        headers=hdr,
                        json={"to_user_id": forensic_id, "note": "Matrix"},
                    )
                    actual_allowed = r.status_code == 200
                elif role in {"investigator", "forensic"}:
                    # Both roles are permitted by RBAC (403 here would only be NOT_CUSTODIAN if not holding, so create/use owned item)
                    if role == "investigator":
                        inv_eid = f"EVD-INV-{uuid.uuid4().hex[:5]}"
                        client.post(
                            "/api/v1/evidence",
                            headers=hdr,
                            data={
                                "evidence_id": inv_eid,
                                "case_ref": "RBAC-INV",
                                "title": "Inv Test",
                                "description": "Inv test",
                                "evidence_type": "document",
                                "collection_location": "HQ",
                                "file": (io.BytesIO(b"%PDF-1.4\nTest\n"), "t.pdf"),
                            },
                            content_type="multipart/form-data",
                        )
                        r = client.post(
                            f"/api/v1/evidence/{inv_eid}/transfer",
                            headers=hdr,
                            json={"to_user_id": forensic_id, "note": "Matrix"},
                        )
                    else:
                        client.post(
                            f"/api/v1/evidence/{base_eid}/transfer/accept",
                            headers=hdr,
                            json={"note": "Accept for matrix"},
                        )
                        inv_id = next(
                            c["id"]
                            for c in client.get("/api/v1/users/custodians", headers=hdr).get_json()["custodians"]
                            if c["username"] == "investigator1"
                        )
                        r = client.post(
                            f"/api/v1/evidence/{base_eid}/transfer",
                            headers=hdr,
                            json={"to_user_id": inv_id, "note": "Return"},
                        )
                    actual_allowed = r.status_code == 200
                else:
                    r = client.post(
                        f"/api/v1/evidence/{base_eid}/transfer",
                        headers=hdr,
                        json={"to_user_id": forensic_id, "note": "Matrix"},
                    )
                    actual_allowed = r.status_code == 200
            elif action_name.startswith("Start Analysis"):
                # Prepare InCustody forensic item for forensic role
                if role == "forensic":
                    ana_eid = f"EVD-ANA-{uuid.uuid4().hex[:5]}"
                    client.post(
                        "/api/v1/evidence",
                        headers=tokens["police"],
                        data={
                            "evidence_id": ana_eid,
                            "case_ref": "RBAC-ANA",
                            "title": "Ana Test",
                            "description": "Ana test",
                            "evidence_type": "document",
                            "collection_location": "HQ",
                            "file": (io.BytesIO(b"%PDF-1.4\nTest\n"), "t.pdf"),
                        },
                        content_type="multipart/form-data",
                    )
                    client.post(
                        f"/api/v1/evidence/{ana_eid}/transfer",
                        headers=tokens["police"],
                        json={"to_user_id": forensic_id},
                    )
                    client.post(
                        f"/api/v1/evidence/{ana_eid}/transfer/accept", headers=hdr, json={}
                    )
                    r = client.post(
                        f"/api/v1/evidence/{ana_eid}/analysis/start", headers=hdr, json={}
                    )
                else:
                    r = client.post(
                        f"/api/v1/evidence/{base_eid}/analysis/start", headers=hdr, json={}
                    )
                actual_allowed = r.status_code == 200
            elif action_name.startswith("Verify Integrity"):
                if role in {"forensic", "court"}:
                    ver_eid = f"EVD-VER-{role}-{uuid.uuid4().hex[:4]}"
                    client.post(
                        "/api/v1/evidence",
                        headers=tokens["police"],
                        data={
                            "evidence_id": ver_eid,
                            "case_ref": "RBAC-VER",
                            "title": "Ver Test",
                            "description": "Ver test",
                            "evidence_type": "document",
                            "collection_location": "HQ",
                            "file": (io.BytesIO(b"%PDF-1.4\nTest\n"), "t.pdf"),
                        },
                        content_type="multipart/form-data",
                    )
                    target_uid = next(
                        c["id"]
                        for c in client.get(
                            "/api/v1/users/custodians", headers=tokens["police"]
                        ).get_json()["custodians"]
                        if c["username"] == f"{role}1"
                    )
                    client.post(
                        f"/api/v1/evidence/{ver_eid}/transfer",
                        headers=tokens["police"],
                        json={"to_user_id": target_uid},
                    )
                    client.post(
                        f"/api/v1/evidence/{ver_eid}/transfer/accept", headers=hdr, json={}
                    )
                    r = client.post(f"/api/v1/evidence/{ver_eid}/verify", headers=hdr)
                else:
                    r = client.post(f"/api/v1/evidence/{base_eid}/verify", headers=hdr)
                actual_allowed = r.status_code == 200
            elif action_name.startswith("Mark Presented"):
                # EVD-2026-0004 is Verified; create fresh Verified item for court
                if role == "court":
                    pre_eid = f"EVD-PRE-{uuid.uuid4().hex[:5]}"
                    client.post(
                        "/api/v1/evidence",
                        headers=tokens["police"],
                        data={
                            "evidence_id": pre_eid,
                            "case_ref": "RBAC-PRE",
                            "title": "Pre Test",
                            "description": "Pre test",
                            "evidence_type": "document",
                            "collection_location": "HQ",
                            "file": (io.BytesIO(b"%PDF-1.4\nTest\n"), "t.pdf"),
                        },
                        content_type="multipart/form-data",
                    )
                    court_id = next(
                        c["id"]
                        for c in client.get(
                            "/api/v1/users/custodians", headers=tokens["police"]
                        ).get_json()["custodians"]
                        if c["username"] == "court1"
                    )
                    client.post(
                        f"/api/v1/evidence/{pre_eid}/transfer",
                        headers=tokens["police"],
                        json={"to_user_id": court_id},
                    )
                    client.post(
                        f"/api/v1/evidence/{pre_eid}/transfer/accept", headers=hdr, json={}
                    )
                    client.post(f"/api/v1/evidence/{pre_eid}/verify", headers=hdr)
                    r = client.post(f"/api/v1/evidence/{pre_eid}/present", headers=hdr, json={})
                else:
                    r = client.post(f"/api/v1/evidence/{base_eid}/present", headers=hdr, json={})
                actual_allowed = r.status_code == 200
            elif action_name.startswith("Archive"):
                if role == "admin":
                    arc_eid = f"EVD-ARC-{uuid.uuid4().hex[:5]}"
                    client.post(
                        "/api/v1/evidence",
                        headers=tokens["police"],
                        data={
                            "evidence_id": arc_eid,
                            "case_ref": "RBAC-ARC",
                            "title": "Arc Test",
                            "description": "Arc test",
                            "evidence_type": "document",
                            "collection_location": "HQ",
                            "file": (io.BytesIO(b"%PDF-1.4\nTest\n"), "t.pdf"),
                        },
                        content_type="multipart/form-data",
                    )
                    court_id = next(
                        c["id"]
                        for c in client.get(
                            "/api/v1/users/custodians", headers=tokens["police"]
                        ).get_json()["custodians"]
                        if c["username"] == "court1"
                    )
                    client.post(
                        f"/api/v1/evidence/{arc_eid}/transfer",
                        headers=tokens["police"],
                        json={"to_user_id": court_id},
                    )
                    client.post(
                        f"/api/v1/evidence/{arc_eid}/transfer/accept",
                        headers=tokens["court"],
                        json={},
                    )
                    client.post(f"/api/v1/evidence/{arc_eid}/verify", headers=tokens["court"])
                    client.post(
                        f"/api/v1/evidence/{arc_eid}/present", headers=tokens["court"], json={}
                    )
                    r = client.post(f"/api/v1/evidence/{arc_eid}/archive", headers=hdr, json={})
                else:
                    r = client.post(f"/api/v1/evidence/{base_eid}/archive", headers=hdr, json={})
                actual_allowed = r.status_code == 200
            elif action_name.startswith("View Full Audit"):
                r = client.get("/api/v1/audit", headers=hdr)
                actual_allowed = r.status_code == 200
            else:
                r = client.get("/api/v1/users", headers=hdr)
                actual_allowed = r.status_code == 200

            actual = "ALLOW" if actual_allowed else f"DENY ({r.status_code})"
            passed = (expected == "ALLOW" and actual_allowed) or (
                expected.startswith("DENY") and not actual_allowed and r.status_code == 403
            )
            matrix_rows.append(
                {
                    "action": action_name,
                    "role": role,
                    "expected": expected,
                    "actual": actual,
                    "pass": passed,
                }
            )

    return matrix_rows


if __name__ == "__main__":
    rows = run_access_control_matrix()
    print(json.dumps(rows, indent=2))
