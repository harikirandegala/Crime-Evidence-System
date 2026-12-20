"""Factory for resolving configured StorageProvider."""

from __future__ import annotations

from flask import Flask

from app.storage.base import StorageProvider
from app.storage.ipfs_storage import IPFSStorage
from app.storage.local_storage import LocalEncryptedStorage


def build_storage_provider(app: Flask) -> StorageProvider:
    """Instantiate configured storage adapter (`local` or `ipfs`)."""
    provider = str(app.config.get("STORAGE_PROVIDER", "local")).lower()
    if provider == "ipfs":
        return IPFSStorage(api_url=app.config["IPFS_API_URL"])
    return LocalEncryptedStorage(base_path=app.config["LOCAL_STORAGE_PATH"])
