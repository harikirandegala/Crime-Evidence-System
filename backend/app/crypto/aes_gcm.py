"""AES-256-GCM authenticated encryption and decryption with per-file 96-bit nonces."""

from __future__ import annotations

import hashlib
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

BLOB_MAGIC = b"EVD1"
NONCE_SIZE = 12  # 96-bit per-file random nonce


class EncryptionError(Exception):
    """Raised when AES-256-GCM encryption or decryption fails."""


def parse_master_key(master_key_hex: str) -> bytes:
    """Decode a 256-bit key from 64-char hex or derive 32 bytes from a >=32-char secret."""
    cleaned = (master_key_hex or "").strip().removeprefix("0x")
    if len(cleaned) == 64:
        try:
            return bytes.fromhex(cleaned)
        except ValueError:
            pass
    if len(cleaned) >= 32 and len(cleaned) != 64:
        # Supports PaaS-generated base64/alphanumeric 256-bit secrets (e.g., Render generateValue)
        return hashlib.sha256(cleaned.encode("utf-8")).digest()
    raise EncryptionError("AES_MASTER_KEY must be 64 hex chars or a secret of at least 32 chars.")


def encrypt_bytes(plaintext: bytes, master_key_hex: str, evidence_id: str) -> bytes:
    """Encrypt plaintext bytes using AES-256-GCM with a fresh 96-bit random nonce.

    Blob format: b"EVD1" (4B) || nonce (12B) || ciphertext+tag.
    Binds `evidence_id` as Associated Authenticated Data (AAD).
    """
    key = parse_master_key(master_key_hex)
    nonce = os.urandom(NONCE_SIZE)
    aesgcm = AESGCM(key)
    aad = evidence_id.encode("utf-8")
    ciphertext = aesgcm.encrypt(nonce, plaintext, aad)
    return BLOB_MAGIC + nonce + ciphertext


def decrypt_bytes(blob: bytes, master_key_hex: str, evidence_id: str) -> bytes:
    """Decrypt an AES-256-GCM blob and verify integrity tag + evidence_id AAD."""
    min_len = len(BLOB_MAGIC) + NONCE_SIZE + 16
    if len(blob) < min_len or not blob.startswith(BLOB_MAGIC):
        raise EncryptionError("Corrupted or invalid encrypted blob header.")

    key = parse_master_key(master_key_hex)
    nonce = blob[len(BLOB_MAGIC) : len(BLOB_MAGIC) + NONCE_SIZE]
    ciphertext = blob[len(BLOB_MAGIC) + NONCE_SIZE :]
    aesgcm = AESGCM(key)
    aad = evidence_id.encode("utf-8")
    try:
        return aesgcm.decrypt(nonce, ciphertext, aad)
    except InvalidTag as exc:
        raise EncryptionError(
            "AES-GCM authentication tag verification failed (tampered or wrong AAD)."
        ) from exc
