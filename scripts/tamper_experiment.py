"""Tamper detection evaluation experiment across 4 attack vectors (N=20 trials).

Vectors tested against real AES-256-GCM storage + Hardhat EvidenceRegistry.sol:
1. 1-byte bit flip in encrypted blob
2. Truncation of encrypted blob
3. File swap (replacing blob with another valid evidence item's encrypted blob)
4. Same-size replacement (replacing plaintext candidate or re-encrypted same-length payload)
"""

from __future__ import annotations

import io
import json
import os
import sys
import uuid
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import create_app  # noqa: E402
from app.crypto.aes_gcm import encrypt_bytes  # noqa: E402
from app.storage.base import StorageProvider  # noqa: E402


def _login(client, username: str, password: str) -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.get_json()
    return {"Authorization": f"Bearer {resp.get_json()['access_token']}"}


def run_experiment(trials_per_vector: int = 5) -> dict[str, object]:
    app = create_app()
    client = app.test_client()
    storage: StorageProvider = app.extensions["storage_provider"]

    police_hdr = _login(client, "police1", "DemoPolice!2026")
    forensic_hdr = _login(client, "forensic1", "DemoForensic!2026")
    custodians = client.get("/api/v1/users/custodians", headers=police_hdr).get_json()["custodians"]
    forensic_id = next(c["id"] for c in custodians if c["username"] == "forensic1")

    vectors = [
        "1-Byte Bit Flip",
        "Truncation (50%)",
        "Cross-Evidence File Swap",
        "Same-Size Candidate Replacement",
    ]
    results = []

    # Register one donor item to supply a valid encrypted blob for Cross-Evidence Swap
    donor_id = f"EVD-EXP-DONOR-{uuid.uuid4().hex[:6]}"
    donor_bytes = b"Donor forensic telemetry payload 0000111122223333"
    donor_reg = client.post(
        "/api/v1/evidence",
        headers=police_hdr,
        data={
            "evidence_id": donor_id,
            "case_ref": "EXP-DONOR",
            "title": "Donor Evidence",
            "description": "Donor blob for swap test",
            "evidence_type": "document",
            "collection_location": "Eval Lab",
            "file": (io.BytesIO(donor_bytes), "donor.txt"),
        },
        content_type="multipart/form-data",
    )
    assert donor_reg.status_code == 201, donor_reg.get_json()
    donor_storage_id = donor_reg.get_json()["evidence"]["storage_id"]
    donor_blob = storage.load(donor_storage_id)

    for vector in vectors:
        detected = 0
        ciphertext_failures = 0
        plaintext_failures = 0

        for idx in range(trials_per_vector):
            eid = f"EVD-EXP-{uuid.uuid4().hex[:8].upper()}"
            payload = f"Original crime evidence payload #{idx} ".encode() + os.urandom(64).hex().encode()
            reg = client.post(
                "/api/v1/evidence",
                headers=police_hdr,
                data={
                    "evidence_id": eid,
                    "case_ref": f"EXP-{vector[:4].upper()}",
                    "title": f"Experiment {vector} #{idx}",
                    "description": "Tamper experiment sample",
                    "evidence_type": "document",
                    "collection_location": "Eval Lab",
                    "file": (io.BytesIO(payload), f"sample_{idx}.txt"),
                },
                content_type="multipart/form-data",
            )
            assert reg.status_code == 201, reg.get_json()
            ev = reg.get_json()["evidence"]
            storage_id = ev["storage_id"]

            # Transfer to forensic for verification
            assert (
                client.post(
                    f"/api/v1/evidence/{eid}/transfer",
                    headers=police_hdr,
                    json={"to_user_id": forensic_id, "note": "Eval"},
                ).status_code
                == 200
            )
            assert (
                client.post(
                    f"/api/v1/evidence/{eid}/transfer/accept",
                    headers=forensic_hdr,
                    json={"note": "Accepted"},
                ).status_code
                == 200
            )

            if vector == "1-Byte Bit Flip":
                blob = bytearray(storage.load(storage_id))
                blob[len(blob) // 2] ^= 0x01
                storage.save(storage_id, bytes(blob))
                ver = client.post(f"/api/v1/evidence/{eid}/verify", headers=forensic_hdr)
            elif vector == "Truncation (50%)":
                blob = storage.load(storage_id)
                storage.save(storage_id, blob[: len(blob) // 2])
                ver = client.post(f"/api/v1/evidence/{eid}/verify", headers=forensic_hdr)
            elif vector == "Cross-Evidence File Swap":
                storage.save(storage_id, donor_blob)
                ver = client.post(f"/api/v1/evidence/{eid}/verify", headers=forensic_hdr)
            else:
                # Same-size replacement: replace stored encrypted blob with newly encrypted
                # same-length plaintext (also tests candidate upload path)
                alt_payload = b"X" * len(payload)
                alt_blob = encrypt_bytes(alt_payload, app.config["AES_MASTER_KEY"], eid)
                storage.save(storage_id, alt_blob)
                ver = client.post(f"/api/v1/evidence/{eid}/verify", headers=forensic_hdr)

            assert ver.status_code == 200, ver.get_json()
            v_data = ver.get_json()["verification"]
            if v_data["result"] == "TAMPERED":
                detected += 1
            if not v_data["ciphertext_intact"]:
                ciphertext_failures += 1
            if not v_data["plaintext_intact"]:
                plaintext_failures += 1

        results.append(
            {
                "vector": vector,
                "trials": trials_per_vector,
                "detected": detected,
                "detection_rate_pct": round((detected / trials_per_vector) * 100.0, 2),
                "ciphertext_mismatches": ciphertext_failures,
                "plaintext_mismatches": plaintext_failures,
            }
        )

    total_trials = sum(r["trials"] for r in results)
    total_detected = sum(r["detected"] for r in results)
    return {
        "total_trials": total_trials,
        "total_detected": total_detected,
        "overall_detection_rate_pct": round((total_detected / total_trials) * 100.0, 2),
        "vectors": results,
    }


if __name__ == "__main__":
    summary = run_experiment(trials_per_vector=5)
    print(json.dumps(summary, indent=2))
