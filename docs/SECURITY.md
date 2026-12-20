# Security Architecture & Threat Controls

Purpose: Documents authentication, RBAC enforcement, AES-256-GCM encryption, key management, upload hardening, and security invariants.  
Last updated: 2026-12-16  
Related files: [docs/ARCHITECTURE.md](./ARCHITECTURE.md), [docs/API.md](./docs/API.md), [docs/DECISIONS.md](./docs/DECISIONS.md), [backend/app/crypto/aes_gcm.py](../backend/app/crypto/aes_gcm.py), [backend/app/crypto/hashing.py](../backend/app/crypto/hashing.py)

---

## 1. Authentication & Session Security

- **Password Hashing**: Argon2id (`argon2-cffi`, `time_cost=2`, `memory_cost=65536`, `parallelism=2`). Passwords are never logged.
- **JWT Lifecycle**: Short-lived access tokens (`JWT_ACCESS_TOKEN_EXPIRES_SECONDS`, default `900s`) and refresh tokens (`604800s`) persisted by `jti` in `refresh_tokens`.
- **Refresh Rotation & Reuse Detection**: Every `/auth/refresh` revokes the old JTI (`replaced_by_jti`) and issues a new pair. Presenting a previously rotated or revoked refresh token immediately revokes all active refresh tokens for that user.
- **Logout Revocation**: `/auth/logout` revokes the refresh token in the database and adds the access token JTI to the blocklist.
- **Brute-Force Lockout**: After `MAX_FAILED_LOGINS` (default `5`), the account locks for `LOCKOUT_MINUTES` (default `15`) returning HTTP `423 ACCOUNT_LOCKED`. Admins can unlock accounts via `PATCH /api/v1/users/{id}/status`.

## 2. Authorization (RBAC)

- Enforced at **both** Flask API decorators (`@roles_required(...)`, default deny) and `EvidenceRegistry.sol` (`AccessControl`).
- Active user status is re-verified on each authenticated request (`get_current_user()`).

## 3. Cryptography & Dual-Hash Integrity

- **AES-256-GCM**: 256-bit `AES_MASTER_KEY` (generated via `python scripts/keygen.py --write-env`), per-file random 96-bit nonce (`os.urandom(12)`), wire format `b"EVD1" || nonce(12B) || ciphertext+tag`. `evidence_id` is bound as Associated Authenticated Data (AAD) so encrypted blobs cannot be swapped across records.
- **Dual-Hash Verification**:
  1. `plaintext_sha256` (streamed SHA-256 of original bytes) is anchored on-chain and indexed in DB.
  2. `ciphertext_sha256` (SHA-256 of encrypted blob) is stored in DB.
  3. Verification checks ciphertext SHA-256 first (detecting off-chain storage corruption/byte flips), then decrypts and checks plaintext SHA-256 against the on-chain hash.

## 4. Upload, Storage & HTTP Hardening

- **File Validation**: Extension whitelist (`ALLOWED_EXTENSIONS`), magic-byte signature verification (`detect_and_validate_file`), filename sanitization (`sanitize_filename`), and `MAX_CONTENT_LENGTH` cap (`MAX_UPLOAD_MB`). Client `Content-Type` headers are never trusted.
- **Path-Traversal Guard**: `LocalEncryptedStorage` validates `Path(storage_id).name == storage_id` and `os.path.commonpath` containment before atomic `tempfile` + `os.replace`.
- **HTTP Hardening**: Locked CORS origins (`CORS_ORIGINS`), rate limiting (`Flask-Limiter`), security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Cache-Control: no-store`), and generic JSON errors without stack traces.
