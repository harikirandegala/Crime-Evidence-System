# Viva Q&A Preparation

Purpose: Anticipated examiner questions and concise, code-grounded answers for the B.Tech final-year viva.  
Last updated: 2026-12-16  
Related files: [docs/ARCHITECTURE.md](./ARCHITECTURE.md), [docs/SECURITY.md](./SECURITY.md), [docs/EVALUATION.md](./EVALUATION.md), [docs/DECISIONS.md](./docs/DECISIONS.md)

---

1. **Why use a blockchain instead of a regular PostgreSQL database with audit triggers?**  
   In a centralized database, a privileged DBA or attacker with OS/DB access can alter rows or rewrite audit history. Anchoring SHA-256 digests and custody transitions on `EvidenceRegistry.sol` creates an append-only, cryptographically verifiable ledger where `scripts/reconcile.py` immediately detects any database drift.

2. **Why store only hashes on-chain and files off-chain?**  
   Storing multi-megabyte CCTV or forensic files directly on-chain causes severe ledger bloat, high latency, and privacy exposure. Our `benchmark.py` shows blockchain write latency remains constant (`~15–25 ms`) regardless of whether the evidence is `1 MB` or `100 MB`.

3. **Why choose a permissioned EVM network (Hardhat / Hyperledger Besu) over public Ethereum or Hyperledger Fabric?**  
   Public blockchains expose sensitive metadata and incur gas fees, violating judicial confidentiality. Hardhat provides a deterministic EVM environment runnable on a 16 GB laptop while keeping the Solidity `AccessControl` contract portable to Hyperledger Besu IBFT/QBFT validators (ADR-002).

4. **How is confidentiality of evidence files protected off-chain?**  
   Every uploaded file is encrypted server-side using **AES-256-GCM** (`backend/app/crypto/aes_gcm.py`) with a 256-bit `AES_MASTER_KEY`, a fresh random **96-bit nonce per file**, and `evidence_id` bound as Associated Authenticated Data (AAD), preventing ciphertext swapping across records.

5. **Why do you store both plaintext SHA-256 and ciphertext SHA-256?**  
   The plaintext SHA-256 (on-chain) proves the unencrypted evidence content has never changed. The ciphertext SHA-256 (in PostgreSQL/SQLite) detects storage-level corruption or byte-flipping before decryption even runs, allowing `/verify` to report whether storage corruption, content tampering, or both occurred (ADR-004).

6. **What happens if the blockchain write fails after the file is encrypted and saved off-chain?**  
   `POST /api/v1/evidence` executes an atomic rollback (`backend/app/blueprints/evidence.py`): on `BlockchainError`, it immediately calls `StorageProvider.delete(stored_id)`, rolls back the SQLAlchemy transaction, and returns `502 CHAIN_WRITE_FAILED`—leaving zero orphan files or DB rows (verified in `test_atomic_rollback_on_chain_failure`).

7. **How are duplicate uploads prevented if a user retries a flaky request?**  
   The frontend generates a UUID `Idempotency-Key` header per upload. If the backend already persisted an `Evidence` row with that key, it returns the existing record (`200`, `idempotent: true`) instead of creating a duplicate on-chain record.

8. **Can an Administrator edit or delete evidence records?**  
   No. Neither the Flask API nor `EvidenceRegistry.sol` exposes update/delete operations on `sha256Hash`, `storageId`, `metadataHash`, or `CustodyRecord[]`. Admins can only manage user accounts, view audit logs, and transition `Presented → Archived` via `archive()`.

9. **Why is RBAC enforced in both Flask and Solidity?**  
   Enforcing RBAC in Flask prevents unauthorized requests early and protects off-chain decryption/downloads, while OpenZeppelin `AccessControl` inside `EvidenceRegistry.sol` guarantees that even direct RPC callers cannot bypass role rules (e.g., only `COURT_ROLE` can call `markPresented`, only `FORENSIC_ROLE` holding custody can call `markUnderAnalysis`).

10. **How do you prevent a malicious client from spoofing `Content-Type` during upload?**  
    `detect_and_validate_file()` (`backend/app/crypto/hashing.py`) ignores client MIME headers, sanitizes filenames to strip path-traversal sequences, enforces `ALLOWED_EXTENSIONS`, and verifies binary magic-byte signatures (`%PDF-`, PNG, JPEG, `ftyp` MP4/MOV, RIFF, etc.).

11. **How does JWT authentication prevent brute-force and token theft?**  
    Passwords use **Argon2id**. Accounts lock (`423 ACCOUNT_LOCKED`) after `MAX_FAILED_LOGINS`. Refresh tokens are stored by `jti` in `refresh_tokens` and rotated on every `/auth/refresh`; reusing a previously rotated token revokes all active refresh tokens for that user.

12. **How does the `StorageProvider` interface support IPFS without breaking local demos?**  
    Both `LocalEncryptedStorage` and `IPFSStorage` implement `StorageProvider` (`save`, `load`, `delete`, `exists`, `health_check`). Because bytes are encrypted *before* calling `save()`, switching `STORAGE_PROVIDER=ipfs` pins encrypted blobs on Kubo IPFS with zero code changes (ADR-003).

13. **What did your evaluation experiments measure?**  
    Across `N = 20` tamper trials (1-byte bit flip, 50% truncation, file swap, same-size replacement), detection rate was **100.0% (20/20)**. At `100 MB`, streaming SHA-256 took `56.76 ms`, AES-256-GCM took `57.22 ms`, on-chain registration took `15.54 ms`, and full decrypt + on-chain verification took `237.11 ms`. All `45/45` RBAC cells passed.

14. **Does the "Analyse Evidence" feature use AI/ML?**  
    No. Per Scope (`PROMPT.md` Section 2), AI-based forensic analysis is explicitly out of scope (`docs/FUTURE_WORK.md`). "Analyse Evidence" models the forensic workflow (`InCustody → UnderAnalysis → InCustody`) plus uploading an encrypted forensic expert report (`ForensicReport`).

15. **What is the limitation of simulating 3 peer nodes on a single laptop?**  
    On one laptop, Hardhat runs a single local EVM process with three distinct peer signer accounts (Police, Forensic Lab, Court). In production deployment, the same unmodified `EvidenceRegistry.sol` contract deploys onto a multi-node Hyperledger Besu IBFT/QBFT network across separate agency hosts.
