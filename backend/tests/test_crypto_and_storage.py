"""Unit tests for streaming SHA-256, magic-byte validation, AES-256-GCM, and StorageProvider."""

from __future__ import annotations

import io
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from app.crypto.aes_gcm import EncryptionError, decrypt_bytes, encrypt_bytes
from app.crypto.hashing import (
    detect_and_validate_file,
    sanitize_filename,
    sha256_bytes,
    sha256_stream,
)
from app.storage.base import StorageError
from app.storage.ipfs_storage import IPFSStorage
from app.storage.local_storage import LocalEncryptedStorage

KEY = "1f" * 32


def test_sha256_stream_matches_bytes():
    data = b"Crime scene CCTV frame payload " * 5000
    expected = sha256_bytes(data)
    stream = io.BytesIO(data)
    digest, length = sha256_stream(stream)
    assert digest == expected
    assert length == len(data)
    assert stream.tell() == 0


def test_magic_byte_validation_and_sanitization():
    allowed = {"pdf", "png", "jpg", "mp4", "txt"}
    assert sanitize_filename("../../etc/passwd") == "passwd"

    safe, mime = detect_and_validate_file("../report final.pdf", b"%PDF-1.7\n...", allowed)
    assert safe == "report_final.pdf"
    assert mime == "application/pdf"

    safe_mp4, mime_mp4 = detect_and_validate_file(
        "cctv.mp4", b"\x00\x00\x00\x18ftypmp42\x00\x00", allowed
    )
    assert safe_mp4 == "cctv.mp4"
    assert mime_mp4 == "video/mp4"

    # Reject disguised binary
    with pytest.raises(ValueError, match="signature"):
        detect_and_validate_file("fake.png", b"%PDF-1.4...", allowed)

    with pytest.raises(ValueError, match="Binary content"):
        detect_and_validate_file("notes.txt", b"hello\x00world", allowed)

    with pytest.raises(ValueError, match="not permitted"):
        detect_and_validate_file("malware.exe", b"MZ\x90\x00", allowed)


def test_aes_gcm_roundtrip_nonce_uniqueness_and_tamper_detection():
    plaintext = b"Sensitive forensic audio recording"
    blob1 = encrypt_bytes(plaintext, KEY, "EVD-2026-0001")
    blob2 = encrypt_bytes(plaintext, KEY, "EVD-2026-0001")

    # Random 96-bit nonce guarantees distinct ciphertexts
    assert blob1 != blob2
    assert decrypt_bytes(blob1, KEY, "EVD-2026-0001") == plaintext

    # Wrong evidence_id AAD fails authentication
    with pytest.raises(EncryptionError):
        decrypt_bytes(blob1, KEY, "EVD-2026-9999")

    # Flipping 1 byte fails authentication
    corrupted = bytearray(blob1)
    corrupted[-1] ^= 0x01
    with pytest.raises(EncryptionError):
        decrypt_bytes(bytes(corrupted), KEY, "EVD-2026-0001")

    # Bad key rejected
    with pytest.raises(EncryptionError):
        encrypt_bytes(plaintext, "abcd", "EVD-2026-0001")


def test_local_encrypted_storage_and_traversal_protection(tmp_path: Path):
    storage = LocalEncryptedStorage(tmp_path / "vault")
    ok, msg = storage.health_check()
    assert ok is True
    assert "Writable" in msg

    saved_id = storage.save("evd-1.enc", b"ciphertext-bytes")
    assert saved_id == "evd-1.enc"
    assert storage.exists("evd-1.enc") is True
    assert storage.load("evd-1.enc") == b"ciphertext-bytes"

    storage.delete("evd-1.enc")
    assert storage.exists("evd-1.enc") is False

    with pytest.raises(StorageError):
        storage.save("../escape.enc", b"bad")
    with pytest.raises(StorageError):
        storage.load("missing.enc")


def test_ipfs_storage_adapter_with_mocked_kubo():
    ipfs = IPFSStorage("http://127.0.0.1:5001")
    with patch("app.storage.ipfs_storage.requests.post") as mock_post:
        mock_post.return_value = MagicMock(
            status_code=200,
            json=lambda: {"Hash": "QmTestCid123", "ID": "12D3KooTestPeer"},
            content=b"enc-data",
        )
        cid = ipfs.save("evd.enc", b"enc-data")
        assert cid == "QmTestCid123"
        assert ipfs.load(cid) == b"enc-data"
        assert ipfs.exists(cid) is True
        ok, _ = ipfs.health_check()
        assert ok is True
        ipfs.delete(cid)
