"""Latency benchmark across 1 MB, 10 MB, and 100 MB evidence files against Hardhat + Flask.

Outputs JSON timing metrics and generates `docs/latency_benchmark.png` chart via Pillow.
"""

from __future__ import annotations

import io
import json
import os
import sys
import time
import uuid
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import create_app  # noqa: E402
from app.blockchain.client import BlockchainClient  # noqa: E402
from app.crypto.aes_gcm import decrypt_bytes, encrypt_bytes  # noqa: E402
from app.crypto.hashing import sha256_bytes, sha256_stream  # noqa: E402
from app.models import UserRole  # noqa: E402
from app.storage.base import StorageProvider  # noqa: E402


def render_chart(rows: list[dict[str, float | int]], out_path: Path) -> None:
    """Render a dark-themed grouped bar chart comparing stage latencies by file size."""
    width, height = 900, 480
    img = Image.new("RGB", (width, height), (15, 23, 42))
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default()

    draw.text((30, 20), "Evidence Pipeline Latency Benchmark (ms) — 1 MB / 10 MB / 100 MB", fill=(248, 250, 252), font=font)

    stages = [
        ("sha256_ms", "SHA-256 Hash", (34, 211, 238)),
        ("encrypt_ms", "AES-256-GCM Encrypt", (34, 197, 94)),
        ("chain_write_ms", "Chain Write + Confirm", (245, 158, 11)),
        ("verify_ms", "Decrypt + Verify (On-Chain)", (167, 139, 250)),
    ]

    max_val = max(float(r[key]) for r in rows for key, _, _ in stages) or 1.0
    chart_left, chart_top, chart_right, chart_bottom = 80, 80, 860, 390
    chart_h = chart_bottom - chart_top

    # Axes
    draw.line([(chart_left, chart_top), (chart_left, chart_bottom)], fill=(148, 163, 184), width=2)
    draw.line([(chart_left, chart_bottom), (chart_right, chart_bottom)], fill=(148, 163, 184), width=2)

    # Grid lines
    for i in range(5):
        y = chart_bottom - int((i / 4) * chart_h)
        val = int((i / 4) * max_val)
        draw.line([(chart_left, y), (chart_right, y)], fill=(30, 41, 59), width=1)
        draw.text((20, y - 6), f"{val}ms", fill=(148, 163, 184), font=font)

    group_w = (chart_right - chart_left) // len(rows)
    bar_w = 34
    for g_idx, row in enumerate(rows):
        gx = chart_left + g_idx * group_w + 45
        draw.text((gx + 40, chart_bottom + 14), f"{row['size_mb']} MB", fill=(248, 250, 252), font=font)
        for s_idx, (key, _, color) in enumerate(stages):
            val = float(row[key])
            bh = max(2, int((val / max_val) * chart_h))
            x0 = gx + s_idx * (bar_w + 8)
            y0 = chart_bottom - bh
            draw.rectangle([x0, y0, x0 + bar_w, chart_bottom], fill=color)
            draw.text((x0, y0 - 14), f"{val:.0f}", fill=color, font=font)

    # Legend
    lx = 80
    for _, label, color in stages:
        draw.rectangle([lx, 435, lx + 14, 449], fill=color)
        draw.text((lx + 20, 436), label, fill=(226, 232, 240), font=font)
        lx += 200

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path)


def run_benchmark(sizes_mb: list[int] | None = None) -> list[dict[str, float | int]]:
    sizes = sizes_mb or [1, 10, 100]
    app = create_app()
    chain: BlockchainClient = app.extensions["blockchain_client"]
    storage: StorageProvider = app.extensions["storage_provider"]
    master_key: str = app.config["AES_MASTER_KEY"]

    rows: list[dict[str, float | int]] = []
    for size_mb in sizes:
        payload = os.urandom(size_mb * 1024 * 1024)
        eid = f"EVD-BENCH-{size_mb}MB-{uuid.uuid4().hex[:6].upper()}"
        stream = io.BytesIO(payload)

        t0 = time.perf_counter()
        sha_hex, _ = sha256_stream(stream)
        sha256_ms = (time.perf_counter() - t0) * 1000.0

        t1 = time.perf_counter()
        encrypted = encrypt_bytes(payload, master_key, eid)
        encrypt_ms = (time.perf_counter() - t1) * 1000.0

        t2 = time.perf_counter()
        storage_id = storage.save(f"{eid}.enc", encrypted)
        storage_write_ms = (time.perf_counter() - t2) * 1000.0

        t3 = time.perf_counter()
        chain.register_evidence(
            actor_role=UserRole.POLICE,
            actor_wallet=None,
            evidence_id=eid,
            plaintext_sha256=sha_hex,
            storage_id=storage_id,
            metadata_uri=f"meta://{eid}",
            metadata_hash=sha_hex,
            note=f"Benchmark {size_mb}MB",
        )
        chain_write_ms = (time.perf_counter() - t3) * 1000.0

        t4 = time.perf_counter()
        loaded = storage.load(storage_id)
        _ct_sha = sha256_bytes(loaded)
        decrypted = decrypt_bytes(loaded, master_key, eid)
        candidate_sha = sha256_bytes(decrypted)
        receipt = chain.verify_hash(
            actor_role=UserRole.FORENSIC,
            actor_wallet=None,
            evidence_id=eid,
            candidate_sha256=candidate_sha,
        )
        verify_ms = (time.perf_counter() - t4) * 1000.0
        assert receipt.intact is True

        # Clean up benchmark blob from local storage
        storage.delete(storage_id)

        rows.append(
            {
                "size_mb": size_mb,
                "sha256_ms": round(sha256_ms, 2),
                "encrypt_ms": round(encrypt_ms, 2),
                "storage_write_ms": round(storage_write_ms, 2),
                "chain_write_ms": round(chain_write_ms, 2),
                "verify_ms": round(verify_ms, 2),
            }
        )

    render_chart(rows, ROOT_DIR / "docs" / "latency_benchmark.png")
    return rows


if __name__ == "__main__":
    results = run_benchmark()
    print(json.dumps(results, indent=2))
