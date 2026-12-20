"""Optional Kubo IPFS HTTP API adapter implementing StorageProvider."""

from __future__ import annotations

import logging

import requests

from app.storage.base import StorageError, StorageProvider

logger = logging.getLogger(__name__)


class IPFSStorage(StorageProvider):
    """Stores AES-256-GCM encrypted blobs on an IPFS Kubo node via HTTP API."""

    provider_name = "ipfs"

    def __init__(self, api_url: str, timeout: int = 15) -> None:
        self.api_url = api_url.rstrip("/")
        self.timeout = timeout

    def save(self, storage_id: str, encrypted_bytes: bytes) -> str:
        try:
            resp = requests.post(
                f"{self.api_url}/api/v0/add",
                files={"file": (storage_id, encrypted_bytes)},
                params={"pin": "true"},
                timeout=self.timeout,
            )
            resp.raise_for_status()
            cid = resp.json()["Hash"]
            return str(cid)
        except Exception as exc:
            raise StorageError(f"IPFS upload failed: {exc}") from exc

    def load(self, storage_id: str) -> bytes:
        try:
            resp = requests.post(
                f"{self.api_url}/api/v0/cat",
                params={"arg": storage_id},
                timeout=self.timeout,
            )
            resp.raise_for_status()
            return resp.content
        except Exception as exc:
            raise StorageError(f"IPFS retrieval failed for {storage_id}: {exc}") from exc

    def delete(self, storage_id: str) -> None:
        try:
            requests.post(
                f"{self.api_url}/api/v0/pin/rm",
                params={"arg": storage_id},
                timeout=self.timeout,
            )
        except Exception as exc:
            # Best-effort unpin during rollback
            logger.warning("IPFS rollback unpin failed for %s: %s", storage_id, exc)

    def exists(self, storage_id: str) -> bool:
        try:
            resp = requests.post(
                f"{self.api_url}/api/v0/object/stat",
                params={"arg": storage_id},
                timeout=self.timeout,
            )
            return resp.status_code == 200
        except Exception:
            return False

    def health_check(self) -> tuple[bool, str]:
        try:
            resp = requests.post(f"{self.api_url}/api/v0/id", timeout=5)
            resp.raise_for_status()
            peer_id = resp.json().get("ID", "unknown")
            return True, f"IPFS Kubo reachable (peer {peer_id[:12]}...)"
        except Exception as exc:
            return False, f"IPFS unreachable: {exc}"
