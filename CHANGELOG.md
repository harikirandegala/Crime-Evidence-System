# Changelog

Purpose: Chronological log of project phases, features, and documentation changes in Keep-a-Changelog format.  
Last updated: 2026-12-16  
Related files: [docs/TASKS.md](./docs/TASKS.md), [README.md](./README.md)

---

## [Unreleased]

### Added — Render Blueprint & Cloud Compatibility
- Added `render.yaml` Blueprint provisioning PostgreSQL (`crime-evidence-db`), Hardhat node (`crime-evidence-chain`), Flask/Gunicorn API (`crime-evidence-api`), and Static React UI (`crime-evidence-ui`).
- Updated `contracts/hardhat.config.js`, `contracts/Dockerfile`, and `backend/Dockerfile` to bind dynamically to `$PORT`, and added automatic `postgres://` → `postgresql+psycopg://` rewriting and `CHAIN_RPC_HOST` / `VITE_API_HOST` resolution.
- Extracted idempotent seeding into `backend/app/seed_data.py` with optional `AUTO_SEED=true` startup support for shell-less free PaaS deployments, and updated `parse_master_key` to accept PaaS-generated 256-bit secrets.

### Added — Live Server Production Docker Setup
- Updated `frontend/nginx.conf` to reverse-proxy `/api/` and `/docs` to `backend:5000` with `client_max_body_size 110M`, and switched Docker frontend builds to relative `VITE_API_BASE_URL=/api/v1` so the UI works from any live server IP or domain.
- Switched `backend/Dockerfile` to Gunicorn (`gunicorn -w 1 --threads 4`) with `ProxyFix` middleware (`backend/app/__init__.py`) and environment-driven `DEMO_MODE` in `ProductionConfig`.
- Added `docker-compose.prod.yml` + `Caddyfile` (hiding DB/RPC ports from public internet and adding automatic HTTPS) and documented cloud VPS deployment in `docs/DEPLOYMENT.md`.

### Added — Phase 8: Container Packaging, UML Diagrams, Hardening & Viva Documentation
- Added `docker-compose.yml` (`db`, `node`, `backend`, `frontend`, optional `ipfs` profile), service Dockerfiles, and `frontend/nginx.conf`; validated with `docker compose config --quiet`.
- Created all 6 PlantUML sources (`diagrams/*.puml`) synced to the implemented codebase and exported `.svg` and `.png` images via `scripts/render_diagrams.py`.
- Completed `docs/UML.md`, `docs/DEPLOYMENT.md`, `README.md`, `docs/VIVA_QA.md`, and ticked the Final Acceptance Checklist in `docs/TASKS.md` after running the automated docs consistency check.

### Added — Phase 7: Tamper Detection Experiment, Latency Benchmarks & RBAC Report
- Implemented `scripts/tamper_experiment.py` (20 trials across 1-byte flip, truncation, file swap, and same-size replacement; 100% tamper detection).
- Implemented `scripts/benchmark.py` measuring SHA-256, AES-256-GCM, storage, chain write, and verification latencies across 1 MB, 10 MB, and 100 MB payloads and generating `docs/latency_benchmark.png`.
- Implemented `scripts/access_control_report.py` verifying all 45 Role × Action cells against live Flask + Hardhat.
- Populated `docs/EVALUATION.md` and `docs/TESTING.md` with measured results and hardware specs.

### Added — Phase 6: Cyber-Forensics React UI, Unit Tests & Live Playwright E2E
- Built dark cyber-forensics React + TypeScript UI (`frontend/src/`) with responsive sidebar/mobile layout (`375px`+), UTC-to-local time rendering, JWT refresh rotation client, and upload progress bar.
- Implemented all 10 pages: Login (with `DEMO_MODE` quick-fill), role-scoped Dashboard, Register Evidence, Evidence Registry (search & multi-filter), Evidence Detail (vertical Custody Timeline, Forensic Report upload/download, role actions), Transfer Custody Inbox, Verify Integrity, Reports, Admin & Audit Console, and `DEMO_MODE`-gated Tamper Demo.
- Verified `eslint`, `tsc --noEmit`, Vite build, `vitest` (`3/3`), and Playwright E2E (`1/1` live register → transfer → analyse → verify → PDF report).

### Added — Phase 5: Investigation Reports (PDF/CSV), Health Endpoint, OpenAPI & Reconcile
- Implemented `backend/app/blueprints/reports.py` (`GET /reports/evidence/{id}`, `/reports/access-log`, `/reports/verification/{id}`, `/reports/history`) generating PDF (ReportLab) and CSV exports with SHA-256 report audit records.
- Implemented `backend/app/blueprints/health.py` (`GET /api/v1/health`) checking API, DB, `StorageProvider`, and blockchain RPC/contract state.
- Implemented dynamic OpenAPI/Swagger UI at `/docs` and `/apispec.json` (`backend/app/openapi.py`).
- Implemented `scripts/reconcile.py` to detect drift between SQLAlchemy cache and `EvidenceRegistry.sol`.
- Added Phase 5 tests (`14/14` pytest passing, `ruff` & `black` clean).

### Added — Phase 4: Evidence Lifecycle API, Web3 Client, Atomic Rollback & Seed Script
- Implemented `BlockchainClient` (`backend/app/blockchain/client.py`) with exported `EvidenceRegistry.abi.json` and role-mapped EVM signers.
- Implemented `backend/app/blueprints/evidence.py` covering registration (with `Idempotency-Key` and atomic storage/DB rollback on chain failure), search/filter, encrypted download, custody transfers, forensic analysis + encrypted report attachment, dual-hash verification, court presentation, and archival.
- Implemented `backend/app/blueprints/audit.py` (`GET /api/v1/audit` scoped by role), `backend/app/blueprints/demo.py` (`DEMO_MODE`-gated byte-flip endpoint), `backend/wsgi.py`, and `scripts/seed.py`.
- Added end-to-end, rollback, tamper-detection, and RBAC matrix pytest cases (`12/12` passing, `ruff` & `black` clean).

### Added — Phase 3: Backend Core, Auth, RBAC, Crypto & Storage Providers
- Implemented SQLAlchemy 2.0 schema (`users`, `evidence`, `custody_events`, `forensic_reports`, `access_logs`, `verification_logs`, `reports`, `refresh_tokens`) and generated initial Alembic migration (`9abeae399108`).
- Implemented Argon2id password hashing, JWT access/refresh token rotation with reuse revocation, account lockout (`423`), and logout revocation in `backend/app/blueprints/auth.py`.
- Implemented least-privilege `@roles_required` RBAC and Admin user CRUD endpoints (`GET/POST /users`, `PATCH /users/{id}/role|status`, `GET /users/custodians`) in `backend/app/blueprints/users.py`.
- Implemented streaming SHA-256 + magic-byte validation, AES-256-GCM encryption (per-file 96-bit nonce + `evidence_id` AAD), `LocalEncryptedStorage`, `IPFSStorage`, and `scripts/keygen.py`.
- Added 8 pytest unit/integration tests (`ruff`, `black`, and `pytest` passing).

### Added — Phase 2: Smart Contract (`EvidenceRegistry.sol`) & Hardhat Test Suite
- Implemented `contracts/contracts/EvidenceRegistry.sol` with OpenZeppelin `AccessControl` (5 roles), 9-state lifecycle enum matching the UML state chart, immutable evidence registration, custody transfers (`request`/`accept`/`reject`), analysis transitions, on-chain hash verification, presentation, archival, custom errors, and NatSpec docs.
- Added `contracts/scripts/deploy.js` deploying `EvidenceRegistry`, assigning all 5 role addresses, and exporting ABI/deployment JSON.
- Added 12 comprehensive Hardhat tests in `contracts/test/EvidenceRegistry.test.js` achieving 100% statement/function coverage and 99.14% line coverage, with `solhint` and `prettier` passing.
- Updated `docs/SMART_CONTRACTS.md`, `docs/TESTING.md`, and `docs/TASKS.md`.

### Added — Phase 1: Repository Scaffold, Tooling & Documentation Skeleton
- Initialized repository structure (`contracts/`, `backend/`, `frontend/`, `storage/`, `scripts/`, `diagrams/`, `docs/`).
- Saved `PROMPT.md` verbatim and created `CLAUDE.md` with engineering, security, and documentation-sync rules.
- Added `.env.example`, `.gitignore`, `README.md`, and GitHub Actions CI skeleton (`.github/workflows/ci.yml`).
- Created all 14 structured documentation files under `docs/` including `docs/TASKS.md`, `docs/DECISIONS.md` (ADR-001 to ADR-003), and `docs/FUTURE_WORK.md`.
- Configured Python (`ruff`, `black`, `pytest`) and Node (`eslint`, `prettier`) linting tooling.
