"""Pydantic v2 request and response validation schemas."""

from __future__ import annotations

import re
from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.models import EvidenceType, UserRole

EVM_ADDRESS_RE = re.compile(r"^0x[0-9a-fA-F]{40}$")


class LoginRequest(BaseModel):
    """Login credentials payload."""

    username: str = Field(..., min_length=2, max_length=255)
    password: str = Field(..., min_length=1, max_length=256)


class CreateUserRequest(BaseModel):
    """Admin user creation payload."""

    username: str = Field(..., min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9._-]+$")
    email: str = Field(..., min_length=5, max_length=255)
    full_name: str = Field(..., min_length=2, max_length=120)
    badge_or_dept_id: str = Field(default="", max_length=64)
    role: UserRole
    wallet_address: str | None = Field(default=None, max_length=42)
    password: str = Field(..., min_length=8, max_length=128)

    @field_validator("wallet_address")
    @classmethod
    def validate_wallet(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return None
        if not EVM_ADDRESS_RE.match(value):
            raise ValueError("Invalid EVM wallet address format.")
        return value


class UpdateUserRoleRequest(BaseModel):
    """Admin role reassignment payload."""

    role: UserRole


class UpdateUserStatusRequest(BaseModel):
    """Admin account status/unlock payload."""

    is_active: bool
    unlock_account: bool = False


class TransferRequest(BaseModel):
    """Request custody transfer payload."""

    to_user_id: str = Field(..., min_length=1, max_length=36)
    note: str = Field(default="", max_length=500)


class ActionNoteRequest(BaseModel):
    """Optional note payload for accept, reject, analysis, present, archive."""

    note: str = Field(default="", max_length=500)


class EvidenceMetadataForm(BaseModel):
    """Multipart form metadata for evidence registration."""

    evidence_id: str | None = Field(default=None, min_length=3, max_length=64)
    case_ref: str = Field(..., min_length=2, max_length=64)
    title: str = Field(..., min_length=2, max_length=200)
    description: str = Field(..., min_length=3, max_length=2000)
    evidence_type: EvidenceType
    collection_location: str = Field(..., min_length=2, max_length=255)
    collected_at: datetime | None = None
    note: str = Field(default="Initial evidence collection", max_length=500)
