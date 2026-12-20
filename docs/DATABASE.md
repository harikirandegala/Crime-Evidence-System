# Database Schema & Migrations

Purpose: Documents PostgreSQL/SQLite SQLAlchemy tables, columns, indexes, Alembic migrations, and chain reconciliation strategy.  
Last updated: 2026-12-16  
Related files: [backend/app/models.py](../backend/app/models.py), [backend/alembic/versions/9abeae399108_initial_schema.py](../backend/alembic/versions/9abeae399108_initial_schema.py), [docs/ARCHITECTURE.md](./ARCHITECTURE.md), [docs/SMART_CONTRACTS.md](./SMART_CONTRACTS.md)

---

## 1. Role of the Database

The relational database acts as a **cache and query index** for fast UI filtering, audit logging, and report generation. The blockchain ledger (`EvidenceRegistry.sol`) is the authoritative source of truth for file hashes, custody, and lifecycle status.

## 2. Schema Overview (8 Tables)

| Table | Purpose | Key Columns & Indexes |
|---|---|---|
| `users` | Auth accounts, Argon2id hashes, RBAC roles, lockouts | `id (PK)`, `username (unique, ix)`, `email (unique, ix)`, `role`, `wallet_address (unique)`, `failed_login_attempts`, `locked_until` |
| `evidence` | Indexed evidence metadata, dual hashes, custody state | `id (PK)`, `evidence_id (unique, ix)`, `case_ref (ix)`, `plaintext_sha256 (ix)`, `ciphertext_sha256`, `storage_provider`, `storage_id`, `status`, `tx_hash`, `block_number`, `idempotency_key (unique)`, composite `ix_evidence_status_type` |
| `custody_events` | Mirrored chronological chain-of-custody records | `id (PK)`, `evidence_id (FK, ix)`, `action`, `from_user_id`, `to_user_id`, `tx_hash`, `block_number`, `event_timestamp` |
| `forensic_reports` | Encrypted forensic lab analysis attachments | `id (PK)`, `evidence_id (FK, ix)`, `uploaded_by_id`, `plaintext_sha256`, `ciphertext_sha256`, `storage_id` |
| `access_logs` | Immutable audit trail for auth, reads, downloads, and actions | `id (PK)`, `user_id (ix)`, `evidence_id (ix)`, `action (ix)`, `ip_address`, `status_code`, `created_at (ix)` |
| `verification_logs` | Dual-hash integrity verification diagnostics | `id (PK)`, `evidence_id (FK, ix)`, `mode`, `ciphertext_intact`, `plaintext_intact`, `overall_result`, `failure_reason`, `tx_hash` |
| `reports` | Audit record of exported PDF/CSV investigation reports | `id (PK)`, `report_type`, `evidence_id (ix)`, `format`, `file_sha256`, `generated_by_id` |
| `refresh_tokens` | Persisted JWT refresh JTIs for rotation & reuse revocation | `id (PK)`, `jti (unique, ix)`, `user_id (FK, ix)`, `expires_at`, `revoked_at`, `replaced_by_jti` |

## 3. Running Migrations

```powershell
cd backend
..\.venv\Scripts\alembic.exe upgrade head
```

## 4. Reconciliation

Run `python scripts/reconcile.py` to compare `evidence` and `custody_events` against `EvidenceRegistry.sol` on-chain state (`getEvidenceCount`, `getEvidence`, `getCustodyHistory`). It reports missing records, SHA-256/status/storage mismatches, and custody-event count drift (exit code `0` if clean, `1` on drift).
