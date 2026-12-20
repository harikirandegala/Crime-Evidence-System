# REST API Reference

Purpose: Canonical specification for all `/api/v1` endpoints, request/response schemas, RBAC rules, and error payloads.  
Last updated: 2026-12-16  
Related files: [docs/ARCHITECTURE.md](./ARCHITECTURE.md), [docs/SECURITY.md](./SECURITY.md), [docs/SMART_CONTRACTS.md](./SMART_CONTRACTS.md)

---

## 1. Conventions

- Base path: `/api/v1`
- OpenAPI / Swagger UI: `/docs` (configured in Phase 5)
- Timestamps: UTC ISO-8601
- Error envelope: `{ "error": { "code": "...", "message": "...", "details": ... } }`

## 2. Implemented Endpoints (Auth & Users — Phase 3)

### Auth (`/api/v1/auth`)
- `POST /api/v1/auth/login` — Public (rate-limited 10/min). Body: `{ username, password }`. Returns `{ access_token, refresh_token, token_type, user }`. Returns `423 ACCOUNT_LOCKED` after `MAX_FAILED_LOGINS`.
- `POST /api/v1/auth/refresh` — Requires Refresh JWT. Rotates refresh token (`401 TOKEN_REVOKED` on reuse).
- `POST /api/v1/auth/logout` — Requires JWT. Revokes refresh/access tokens and logs `LOGOUT`.
- `GET /api/v1/auth/me` — Requires Access JWT. Returns `{ user }`.

### Users (`/api/v1/users`)
- `GET /api/v1/users/custodians` — Any authenticated role. Returns active Police, Investigator, Forensic, and Court users for transfer selection.
- `GET /api/v1/users` — `admin` only. Lists all user accounts.
- `POST /api/v1/users` — `admin` only. Creates a user (`username`, `email`, `full_name`, `role`, `password`, optional `wallet_address`, `badge_or_dept_id`).
- `PATCH /api/v1/users/{id}/role` — `admin` only. Updates user role.
- `PATCH /api/v1/users/{id}/status` — `admin` only. Activates/deactivates or unlocks (`unlock_account: true`) a user.

## 3. Implemented Endpoints (Evidence, Custody, Verification, Audit, Demo — Phase 4)

### Evidence (`/api/v1/evidence`)
- `POST /api/v1/evidence` — `police`, `investigator`. Multipart upload (`file`, `case_ref`, `title`, `description`, `evidence_type`, `collection_location`, optional `evidence_id`, `collected_at`, `note`). Supports `Idempotency-Key` header. Streams SHA-256, encrypts AES-256-GCM, stores off-chain, anchors on `EvidenceRegistry.sol` with atomic rollback on chain failure.
- `GET /api/v1/evidence` — Any authenticated role (visibility-scoped). Filters: `search`, `status`, `evidence_type`, `case_ref`, `date_from`, `date_to`, `page`, `per_page`.
- `GET /api/v1/evidence/{id}` — Visibility-scoped. Logs `READ` to `access_logs`.
- `GET /api/v1/evidence/{id}/download` — `police`, `investigator`, `forensic`, `court` (visibility-scoped). Decrypts AES-256-GCM and logs `DOWNLOAD`.
- `GET /api/v1/evidence/{id}/forensic-reports/{report_id}/download` — Operational roles (visibility-scoped). Decrypts attached forensic report.
- `GET /api/v1/evidence/{id}/history` — Chronological `custody_events`, `forensic_reports`, `verification_logs` (plus `access_logs` for `admin` and `investigator`).

### Custody, Analysis, Verification & Lifecycle (`/api/v1/evidence/{id}/...`)
- `POST /api/v1/evidence/{id}/transfer` — `police`, `investigator`, `forensic` (must hold custody). Body: `{ to_user_id, note }`.
- `POST /api/v1/evidence/{id}/transfer/accept` — Pending custodian (`police`, `investigator`, `forensic`, `court`).
- `POST /api/v1/evidence/{id}/transfer/reject` — Pending custodian. Restores prior status.
- `POST /api/v1/evidence/{id}/analysis/start` — `forensic` holding custody (`InCustody → UnderAnalysis`).
- `POST /api/v1/evidence/{id}/analysis/complete` — `forensic` holding custody (`UnderAnalysis → InCustody`), optional multipart `report_file`.
- `POST /api/v1/evidence/{id}/verify` — `forensic`, `court` (visibility-scoped). Optional multipart `file` candidate; checks ciphertext SHA-256 + AES-GCM + plaintext SHA-256 vs on-chain hash and anchors result on-chain.
- `POST /api/v1/evidence/{id}/present` — `court` (`Verified → Presented`).
- `POST /api/v1/evidence/{id}/archive` — `admin` (`Presented → Archived`).

### Audit & Demo (`/api/v1/audit`, `/api/v1/demo`)
- `GET /api/v1/audit` — `admin` (all logs) or `investigator` (scoped to assigned evidence). Filters: `action`, `evidence_id`, `user_id` (admin only).
- `POST /api/v1/demo/tamper/{id}` — Requires `DEMO_MODE=true`. Flips 1 byte in `LocalEncryptedStorage` blob without touching DB/chain.

## 4. Implemented Endpoints (Reports, Health, OpenAPI — Phase 5)

### Reports (`/api/v1/reports`)
- `GET /api/v1/reports/evidence/{id}?format=pdf|csv` — Visibility-scoped. Exports full evidence metadata, dual SHA-256 hashes, registration & custody transaction hashes, chronological custody timeline, and verification runs.
- `GET /api/v1/reports/access-log?format=csv|pdf` — `admin` (all logs) or `investigator` (assigned cases).
- `GET /api/v1/reports/verification/{id}?format=pdf|csv` — Visibility-scoped verification history report.
- `GET /api/v1/reports/history` — Lists recently generated report SHA-256 audit records.

### Health & OpenAPI
- `GET /api/v1/health` — Public health status for `api`, `database`, `storage`, and `blockchain` (`200` when DB & storage are healthy, `503` otherwise).
- `GET /docs` and `GET /apispec.json` — Interactive Swagger UI and dynamically generated OpenAPI 2.0 specification synced with Flask routes.
- **Evidence**: `POST /api/v1/evidence`, `GET /api/v1/evidence`, `GET /api/v1/evidence/{id}`, `GET /api/v1/evidence/{id}/download`, `GET /api/v1/evidence/{id}/history`
- **Custody & Analysis**: `POST /api/v1/evidence/{id}/transfer`, `POST /api/v1/evidence/{id}/transfer/accept`, `POST /api/v1/evidence/{id}/transfer/reject`, `POST /api/v1/evidence/{id}/analysis/start`, `POST /api/v1/evidence/{id}/analysis/complete`
- **Verification**: `POST /api/v1/evidence/{id}/verify`
- **Reports**: `GET /api/v1/reports/evidence/{id}?format=pdf|csv`, `GET /api/v1/reports/access-log`, `GET /api/v1/reports/verification/{id}`
- **Audit (Admin)**: `GET /api/v1/audit`

*(Detailed schemas and status codes will be added in Phases 3–5 as endpoints are implemented.)*
