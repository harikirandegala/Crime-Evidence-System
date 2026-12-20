# System Architecture

Purpose: Describes the layered architecture, trust boundaries, off-chain/on-chain split, and component responsibilities.  
Last updated: 2026-12-16  
Related files: [README.md](../README.md), [docs/SMART_CONTRACTS.md](./SMART_CONTRACTS.md), [docs/DATABASE.md](./DATABASE.md), [docs/SECURITY.md](./SECURITY.md), [docs/UML.md](./UML.md)

---

## 1. High-Level Layers

1. **Users & Roles**: Police Officer, Investigation Officer, Forensic Expert (Lab), Court / Judge, Admin.
2. **Web Application (React + Vite + TypeScript)**: Role-based cyber-forensics UI communicating exclusively with `/api/v1`.
3. **Backend API (Python Flask)**: Authentication (JWT + RBAC), input validation, server-side SHA-256 hashing, AES-256-GCM encryption/decryption, blockchain transaction orchestration, PDF/CSV report generation, and audit logging.
4. **Off-Chain Encrypted Storage (`StorageProvider`)**:
   - `LocalEncryptedStorage` (default): AES-256-GCM encrypted files stored under `LOCAL_STORAGE_PATH` with per-file 96-bit nonces.
   - `IPFSStorage` (optional): Kubo HTTP API adapter storing encrypted blobs on IPFS.
5. **Smart Contracts (`EvidenceRegistry.sol`)**: Solidity 0.8.x contract enforcing RBAC (`AccessControl`) and evidence lifecycle state transitions (`Collected → Registered → InCustody ⇄ InTransit / UnderAnalysis → Verified → Presented → Archived` or `Tampered`).
6. **Permissioned Blockchain Ledger**: Hardhat local EVM node (dev/demo), portable to Hyperledger Besu, simulating three validator/peer identities (Police, Forensic Lab, Court).
7. **Database (PostgreSQL / SQLite dev)**: Relational cache and query index (`users`, `evidence`, `custody_events`, `access_logs`, `verification_logs`, `reports`, `refresh_tokens`). The blockchain remains the source of truth for hashes, custody, and status.

## 2. On-Chain vs Off-Chain Data Split

- **On-Chain**: `evidenceId`, `sha256Hash` (plaintext SHA-256), `storageId`, `metadataHash` / `metadataURI`, `currentCustodian`, `status`, `createdAt`, and `CustodyRecord[]`. No PII (names/emails) is stored on-chain.
- **Off-Chain Encrypted Storage**: Raw evidence bytes encrypted with AES-256-GCM.
- **Database**: User accounts, searchable metadata, ciphertext SHA-256 hash (for storage-corruption detection), mirrored custody events, access logs, verification logs, and report metadata.

## 3. Atomic Write & Rollback Flow

Implemented in [backend/app/blueprints/evidence.py](../backend/app/blueprints/evidence.py) and [backend/app/blockchain/client.py](../backend/app/blockchain/client.py):

1. **Validate & Hash**: Inspect extension and file magic bytes; stream original bytes to compute `plaintext_sha256`.
2. **Encrypt & Store**: Encrypt with AES-256-GCM (random 96-bit nonce + `evidence_id` AAD), compute `ciphertext_sha256`, write encrypted blob via `StorageProvider.save()`.
3. **Anchor On-Chain**: Call `EvidenceRegistry.registerEvidence(...)` signed by the actor's mapped EVM signer.
4. **Rollback on Failure**: If the chain write fails (`BlockchainError`), immediately delete the stored encrypted blob (`StorageProvider.delete()`) and roll back the SQLAlchemy transaction, returning HTTP `502 CHAIN_WRITE_FAILED` with zero orphan files or DB rows.
5. **Persist & Audit**: Commit `Evidence`, `CustodyEvent`, and `AccessLog` rows together.
