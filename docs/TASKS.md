# Phase & Task Tracker

Purpose: Live checklist of all 8 build phases, open items, blockers, and final acceptance criteria.  
Last updated: 2026-12-16  
Related files: [PROMPT.md](../PROMPT.md), [CLAUDE.md](../CLAUDE.md), [CHANGELOG.md](../CHANGELOG.md)

---

## Phase Checklist

- [x] **Phase 1: Repo scaffold, tooling, `CLAUDE.md`, docs skeleton, `.env.example`, CI skeleton**
  - [x] Initialize git repository and `.gitignore`
  - [x] Save `PROMPT.md` verbatim and create `CLAUDE.md`
  - [x] Create `.env.example` and `README.md`
  - [x] Create all 14 `docs/*.md` files with headers and ADRs (`DECISIONS.md`)
  - [x] Configure Python (`ruff`, `black`, `pytest`) and JS/TS (`eslint`, `prettier`) tooling
  - [x] Add `.github/workflows/ci.yml`
  - [x] Exit check: lint passes, `docs/TASKS.md` created

- [x] **Phase 2: Smart contract + Hardhat tests + deploy script**
  - [x] Implement `contracts/contracts/EvidenceRegistry.sol` with NatSpec and OpenZeppelin `AccessControl`
  - [x] Implement deploy script (`contracts/scripts/deploy.js`)
  - [x] Write Hardhat tests covering all roles, state transitions, events, and errors (≥ 90% coverage — measured 99.14% lines / 100% stmts / 100% funcs)
  - [x] Update `docs/SMART_CONTRACTS.md`, `docs/TESTING.md`, `CHANGELOG.md`

- [x] **Phase 3: Backend core — models, migrations, auth, RBAC, storage provider, hashing & AES**
  - [x] SQLAlchemy models + Alembic migrations (`9abeae399108_initial_schema.py`)
  - [x] Auth blueprint (`login`, `refresh`, `logout`, `me`, lockout, Argon2id, JWT rotation)
  - [x] RBAC decorators enforcing 5-role permission matrix + Admin user endpoints
  - [x] Streamed SHA-256, AES-256-GCM (96-bit random nonce + AAD), `LocalEncryptedStorage` & `IPFSStorage`
  - [x] `scripts/keygen.py` and `pytest` unit tests green (8/8 passed)

- [x] **Phase 4: Evidence flow — upload → hash → encrypt → chain → DB, transfers, analysis, verification, audit**
  - [x] Web3 chain client (`EvidenceRegistry.sol` integration) with atomic rollback on failure
  - [x] Evidence CRUD, download, history, idempotency key, upload magic-byte validation
  - [x] Custody transfer (`request`, `accept`, `reject`) and forensic analysis (`start`, `complete` + encrypted report upload)
  - [x] Integrity verification (`Intact` vs `Tampered`, ciphertext vs plaintext check, on-chain anchor)
  - [x] Audit log endpoints, `DEMO_MODE` tamper endpoint, `scripts/seed.py`
  - [x] End-to-end API & rollback `pytest` suite green (12/12 passed)

- [x] **Phase 5: Reports (PDF/CSV), reconcile script, health endpoint, OpenAPI docs**
  - [x] PDF and CSV report generation (`evidence`, `access-log`, `verification`, `history`)
  - [x] `scripts/reconcile.py` comparing DB cache vs on-chain state
  - [x] `GET /api/v1/health` (API, DB, chain, storage)
  - [x] Swagger/OpenAPI spec at `/docs` and `/apispec.json` (14/14 pytest green)

- [x] **Phase 6: Frontend pages and flows**
  - [x] Cyber-forensics dark theme, responsive layout, accessible contrast (`frontend/src/styles/theme.css`)
  - [x] All 10 pages (Login, Dashboard, Register, List, Detail/Timeline, Transfer, Verify, Reports, Admin, Tamper Demo)
  - [x] Vitest/RTL tests (3/3) and Playwright E2E (1/1) green, responsive check verified

- [x] **Phase 7: Evaluation scripts, benchmarks, tamper experiment, access-control report**
  - [x] `scripts/tamper_experiment.py` (20/20 detected = 100.0%)
  - [x] `scripts/benchmark.py` (1 MB, 10 MB, 100 MB + `docs/latency_benchmark.png`)
  - [x] `scripts/access_control_report.py` (45/45 Role × Action cells passing)
  - [x] Real measured numbers recorded in `docs/EVALUATION.md`

- [x] **Phase 8: Hardening, docs pass, UML regeneration, viva Q&A, final report**
  - [x] `docker-compose.yml` + Dockerfiles + Windows no-Docker & Docker Compose run verification (`docker compose up --build` verified live)
  - [x] Six PlantUML diagrams in `diagrams/` + exported SVG/PNG images
  - [x] Complete `docs/VIVA_QA.md` and `docs/USER_GUIDE.md` 5-minute demo script
  - [x] Full docs consistency check & Final Acceptance Checklist verification

---

## Final Acceptance Checklist (Section 13)

- [x] All 9 abstract modules implemented and demonstrable (`auth`, `evidence`, `upload`, `sha256`, `blockchain`, `smart contract`, `custody`, `verify`, `reports`)
- [x] Out-of-scope items not built; deviations recorded in `docs/DECISIONS.md` (ADR-001 to ADR-004, `docs/FUTURE_WORK.md`)
- [x] Role matrix enforced in contract **and** API, with tests for each cell (`12/12` Hardhat tests, `14/14` pytest, `45/45` RBAC matrix cells)
- [x] Registering evidence returns a SHA-256 hash and an on-chain tx receipt
- [x] Files are AES-256-GCM encrypted at rest; nothing but hashes and metadata on-chain
- [x] Verification correctly reports Intact vs Tampered, and the tamper demo works live (`20/20` tamper trials = 100%)
- [x] Custody timeline complete and chronological for every evidence item
- [x] PDF and CSV reports generate correct data
- [x] Failed chain write leaves no orphan file or DB row (`test_atomic_rollback_on_chain_failure`)
- [x] All tests, linters and CI green; contract coverage ≥ 90% (`100%` stmts, `99.14%` lines, `100%` funcs)
- [x] Evaluation (tamper detection, latency, access control) has real measured results (`docs/EVALUATION.md` + `docs/latency_benchmark.png`)
- [x] Six UML diagrams regenerated from the final design (`diagrams/*.puml`, `.svg`, `.png`)
- [x] Every doc in section 10 exists, is current, and passes the docs consistency check
- [x] `docker compose up` and the Windows no-Docker path both start the full system (both verified live: Windows PowerShell + Playwright E2E, and `docker compose up --build` with `/api/v1/health` returning `"status": "ok"`)
- [x] No secrets committed; `.env.example` complete

## Open Items / Blockers

- None at Phase 1 scaffold.
