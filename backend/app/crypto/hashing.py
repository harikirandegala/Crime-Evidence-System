"""Server-side streaming SHA-256 hashing and upload file validation."""

from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path
from typing import BinaryIO

CHUNK_SIZE = 65536

MAGIC_SIGNATURES: list[tuple[bytes, str, set[str]]] = [
    (b"%PDF-", "application/pdf", {"pdf"}),
    (b"\x89PNG\r\n\x1a\n", "image/png", {"png"}),
    (b"\xff\xd8\xff", "image/jpeg", {"jpg", "jpeg"}),
    (b"RIFF", "audio/wav", {"wav", "avi"}),
    (b"ID3", "audio/mpeg", {"mp3"}),
    (b"\xff\xfb", "audio/mpeg", {"mp3"}),
    (b"\x1a\x45\xdf\xa3", "video/x-matroska", {"mkv"}),
]

FILENAME_SAFE_RE = re.compile(r"[^A-Za-z0-9._-]+")


def sanitize_filename(filename: str) -> str:
    """Sanitize uploaded filename to prevent path traversal and unsafe characters."""
    base = Path(filename or "evidence.bin").name
    cleaned = FILENAME_SAFE_RE.sub("_", base).strip("._")
    return cleaned or "evidence.bin"


def sha256_bytes(data: bytes) -> str:
    """Compute lowercase hex SHA-256 digest of in-memory bytes."""
    return hashlib.sha256(data).hexdigest()


def sha256_stream(stream: BinaryIO, chunk_size: int = CHUNK_SIZE) -> tuple[str, int]:
    """Stream a binary file object and return (sha256_hex, total_bytes)."""
    digest = hashlib.sha256()
    total = 0
    stream.seek(0)
    while True:
        chunk = stream.read(chunk_size)
        if not chunk:
            break
        digest.update(chunk)
        total += len(chunk)
    stream.seek(0)
    return digest.hexdigest(), total


def detect_and_validate_file(
    filename: str,
    header_bytes: bytes,
    allowed_extensions: set[str],
) -> tuple[str, str]:
    """Validate file extension and inspect magic bytes (never trusting client MIME).

    Returns (sanitized_filename, server_detected_mime_type).
    Raises ValueError if extension or magic signature is rejected.
    """
    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower().lstrip(".")
    if not ext or ext not in allowed_extensions:
        raise ValueError(f"File extension '.{ext}' is not permitted.")

    # Check MP4/MOV ftyp box at offset 4
    if ext in {"mp4", "mov"} and len(header_bytes) >= 12 and header_bytes[4:8] == b"ftyp":
        return safe_name, "video/mp4" if ext == "mp4" else "video/quicktime"

    # Check WEBP RIFF....WEBP
    if (
        ext == "webp"
        and len(header_bytes) >= 12
        and header_bytes[:4] == b"RIFF"
        and header_bytes[8:12] == b"WEBP"
    ):
        return safe_name, "image/webp"

    for magic, mime, valid_exts in MAGIC_SIGNATURES:
        if header_bytes.startswith(magic):
            if ext in valid_exts:
                return safe_name, mime
            raise ValueError(f"File content signature ({mime}) does not match extension '.{ext}'.")

    # Plaintext structured formats (txt, json, csv): reject null bytes / binary garbage
    if ext in {"txt", "json", "csv"}:
        if b"\x00" in header_bytes:
            raise ValueError(f"Binary content rejected for text extension '.{ext}'.")
        mime_map = {"txt": "text/plain", "json": "application/json", "csv": "text/csv"}
        return safe_name, mime_map[ext]

    # Reject unknown binary masquerading as media/docs
    raise ValueError(f"Unrecognized or invalid file signature for extension '.{ext}'.")


def normalize_hex_hash(hex_str: str) -> bytes:
    """Convert a 64-char SHA-256 hex string (with or without 0x) into 32 raw bytes."""
    cleaned = hex_str.lower().removeprefix("0x")
    if len(cleaned) != 64:
        raise ValueError("Expected 64-character SHA-256 hex digest.")
    return bytes.fromhex(cleaned)


def os_urandom_hex(num_bytes: int = 32) -> str:
    """Return cryptographically secure random hex string."""
    return os.urandom(num_bytes).hex()
