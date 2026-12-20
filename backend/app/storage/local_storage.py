"""Local filesystem implementation of StorageProvider with path-traversal protection."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from app.storage.base import StorageError, StorageProvider


class LocalEncryptedStorage(StorageProvider):
    """Stores AES-256-GCM encrypted blobs under a confined local directory."""

    provider_name = "local"

    def __init__(self, base_path: str | Path) -> None:
        self.base_dir = Path(base_path).resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _safe_path(self, storage_id: str) -> Path:
        clean_id = Path(storage_id).name
        if not clean_id or clean_id in {".", ".."} or clean_id != storage_id:
            raise StorageError("Invalid storage identifier (path traversal rejected).")
        target = (self.base_dir / clean_id).resolve()
        if os.path.commonpath([str(self.base_dir), str(target)]) != str(self.base_dir):
            raise StorageError("Storage path escapes base directory.")
        return target

    def save(self, storage_id: str, encrypted_bytes: bytes) -> str:
        target = self._safe_path(storage_id)
        fd, tmp_name = tempfile.mkstemp(prefix=".tmp_", dir=str(self.base_dir))
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(encrypted_bytes)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_name, target)
        except Exception as exc:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise StorageError(f"Failed to write encrypted blob: {exc}") from exc
        return storage_id

    def load(self, storage_id: str) -> bytes:
        target = self._safe_path(storage_id)
        if not target.is_file():
            raise StorageError(f"Encrypted blob '{storage_id}' not found.")
        return target.read_bytes()

    def delete(self, storage_id: str) -> None:
        target = self._safe_path(storage_id)
        if target.exists():
            target.unlink()

    def exists(self, storage_id: str) -> bool:
        target = self._safe_path(storage_id)
        return target.is_file()

    def health_check(self) -> tuple[bool, str]:
        try:
            self.base_dir.mkdir(parents=True, exist_ok=True)
            probe = self.base_dir / ".healthcheck"
            probe.write_bytes(b"ok")
            probe.unlink()
            return True, f"Writable local storage at {self.base_dir}"
        except Exception as exc:
            return False, f"Local storage error: {exc}"
