"""Abstract off-chain StorageProvider interface."""

from __future__ import annotations

from abc import ABC, abstractmethod


class StorageError(Exception):
    """Raised when off-chain storage read/write/delete fails."""


class StorageProvider(ABC):
    """Abstract storage interface implemented by LocalEncryptedStorage and IPFSStorage."""

    provider_name: str

    @abstractmethod
    def save(self, storage_id: str, encrypted_bytes: bytes) -> str:
        """Persist encrypted bytes and return the final storage identifier."""

    @abstractmethod
    def load(self, storage_id: str) -> bytes:
        """Load encrypted bytes for `storage_id`."""

    @abstractmethod
    def delete(self, storage_id: str) -> None:
        """Delete encrypted blob during transactional rollback."""

    @abstractmethod
    def exists(self, storage_id: str) -> bool:
        """Return True if the encrypted blob exists."""

    @abstractmethod
    def health_check(self) -> tuple[bool, str]:
        """Return (is_healthy, diagnostic_message)."""
