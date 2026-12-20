"""SQLAlchemy database models mirroring off-chain cache, logs, auth, and reports."""

from __future__ import annotations

import enum
import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import Base


def utcnow() -> datetime:
    """Return current timezone-aware UTC datetime."""
    return datetime.now(UTC)


def new_uuid() -> str:
    """Return a canonical UUIDv4 string."""
    return str(uuid.uuid4())


class UserRole(str, enum.Enum):
    """Application & smart-contract roles."""

    POLICE = "police"
    INVESTIGATOR = "investigator"
    FORENSIC = "forensic"
    COURT = "court"
    ADMIN = "admin"


class EvidenceStatus(str, enum.Enum):
    """Evidence lifecycle states matching EvidenceRegistry.sol."""

    COLLECTED = "Collected"
    REGISTERED = "Registered"
    IN_CUSTODY = "InCustody"
    IN_TRANSIT = "InTransit"
    UNDER_ANALYSIS = "UnderAnalysis"
    VERIFIED = "Verified"
    PRESENTED = "Presented"
    ARCHIVED = "Archived"
    TAMPERED = "Tampered"


class EvidenceType(str, enum.Enum):
    """Supported crime evidence categories."""

    CCTV = "cctv"
    IMAGE = "image"
    AUDIO = "audio"
    DOCUMENT = "document"
    FORENSIC_REPORT = "forensic_report"
    OTHER = "other"


class User(Base):
    """Registered system user with RBAC role and optional mapped EVM signer address."""

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    badge_or_dept_id: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    role: Mapped[UserRole] = mapped_column(Enum(UserRole, native_enum=False), nullable=False)
    wallet_address: Mapped[str | None] = mapped_column(String(42), unique=True, nullable=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    failed_login_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class Evidence(Base):
    """Evidence metadata and off-chain hash index (blockchain holds authoritative state)."""

    __tablename__ = "evidence"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    evidence_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    case_ref: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_type: Mapped[EvidenceType] = mapped_column(
        Enum(EvidenceType, native_enum=False), nullable=False
    )
    collection_location: Mapped[str] = mapped_column(String(255), nullable=False)
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(128), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)

    plaintext_sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    ciphertext_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    storage_provider: Mapped[str] = mapped_column(String(32), nullable=False, default="local")
    storage_id: Mapped[str] = mapped_column(String(255), nullable=False)
    metadata_uri: Mapped[str] = mapped_column(String(255), nullable=False)
    metadata_hash: Mapped[str] = mapped_column(String(64), nullable=False)

    status: Mapped[EvidenceStatus] = mapped_column(
        Enum(EvidenceStatus, native_enum=False), nullable=False, default=EvidenceStatus.IN_CUSTODY
    )
    registered_by_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    current_custodian_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    pending_custodian_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    tx_hash: Mapped[str] = mapped_column(String(66), nullable=False)
    block_number: Mapped[int] = mapped_column(BigInteger, nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    registered_by: Mapped[User] = relationship("User", foreign_keys=[registered_by_id])
    current_custodian: Mapped[User] = relationship("User", foreign_keys=[current_custodian_id])
    pending_custodian: Mapped[User | None] = relationship(
        "User", foreign_keys=[pending_custodian_id]
    )
    custody_events: Mapped[list[CustodyEvent]] = relationship(
        "CustodyEvent", back_populates="evidence", order_by="CustodyEvent.event_timestamp"
    )
    forensic_reports: Mapped[list[ForensicReport]] = relationship(
        "ForensicReport", back_populates="evidence", order_by="ForensicReport.created_at"
    )

    __table_args__ = (Index("ix_evidence_status_type", "status", "evidence_type"),)


class CustodyEvent(Base):
    """Mirrored on-chain CustodyRecord events for fast timeline queries."""

    __tablename__ = "custody_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    evidence_id: Mapped[str] = mapped_column(
        ForeignKey("evidence.evidence_id"), nullable=False, index=True
    )
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    from_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    to_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    tx_hash: Mapped[str] = mapped_column(String(66), nullable=False)
    block_number: Mapped[int] = mapped_column(BigInteger, nullable=False)
    event_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    evidence: Mapped[Evidence] = relationship("Evidence", back_populates="custody_events")
    from_user: Mapped[User | None] = relationship("User", foreign_keys=[from_user_id])
    to_user: Mapped[User | None] = relationship("User", foreign_keys=[to_user_id])


class ForensicReport(Base):
    """Encrypted forensic analysis report uploaded during lab examination."""

    __tablename__ = "forensic_reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    evidence_id: Mapped[str] = mapped_column(
        ForeignKey("evidence.evidence_id"), nullable=False, index=True
    )
    uploaded_by_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(128), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    plaintext_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    ciphertext_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    storage_provider: Mapped[str] = mapped_column(String(32), nullable=False, default="local")
    storage_id: Mapped[str] = mapped_column(String(255), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    evidence: Mapped[Evidence] = relationship("Evidence", back_populates="forensic_reports")
    uploaded_by: Mapped[User] = relationship("User", foreign_keys=[uploaded_by_id])


class AccessLog(Base):
    """Immutable application-level audit log of reads, downloads, auth, and state transitions."""

    __tablename__ = "access_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    evidence_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    ip_address: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    user_agent: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    status_code: Mapped[int] = mapped_column(Integer, nullable=False, default=200)
    details: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, index=True
    )

    user: Mapped[User | None] = relationship("User", foreign_keys=[user_id])


class VerificationLog(Base):
    """Detailed log of dual-hash integrity verification runs."""

    __tablename__ = "verification_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    evidence_id: Mapped[str] = mapped_column(
        ForeignKey("evidence.evidence_id"), nullable=False, index=True
    )
    verified_by_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    mode: Mapped[str] = mapped_column(String(32), nullable=False, default="stored")
    ciphertext_intact: Mapped[bool] = mapped_column(Boolean, nullable=False)
    plaintext_intact: Mapped[bool] = mapped_column(Boolean, nullable=False)
    overall_result: Mapped[str] = mapped_column(String(16), nullable=False)
    expected_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    computed_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    expected_ciphertext_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    computed_ciphertext_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    failure_reason: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    tx_hash: Mapped[str | None] = mapped_column(String(66), nullable=True)
    block_number: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    verified_by: Mapped[User] = relationship("User", foreign_keys=[verified_by_id])


class Report(Base):
    """Generated PDF/CSV investigation report audit record."""

    __tablename__ = "reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    report_type: Mapped[str] = mapped_column(String(32), nullable=False)
    evidence_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    format: Mapped[str] = mapped_column(String(8), nullable=False)
    generated_by_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    file_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    generated_by: Mapped[User] = relationship("User", foreign_keys=[generated_by_id])


class RefreshToken(Base):
    """Persisted JWT refresh token JTI table for rotation and revocation."""

    __tablename__ = "refresh_tokens"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    jti: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    replaced_by_jti: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
