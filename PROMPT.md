# MASTER BUILD PROMPT: Blockchain-Based Crime Evidence Management System

> Paste this whole file into your AI coding agent (Claude Code, Cursor, Continue.dev, etc.) as the first message, or save it as `PROMPT.md` in the repo root and tell the agent: "Read PROMPT.md fully and follow it."

---

## 0. ROLE

You are a senior full-stack and blockchain engineer. Build a complete, runnable, well-documented **Blockchain-Based Crime Evidence Management System**. This is a B.Tech final-year project. It must work as a live demo, be explainable in a viva, and match the project abstract and the 17-slide presentation exactly.

Work in phases (section 11). Finish and verify each phase before starting the next. Never claim something works without having run it.

---

## 1. PROJECT SUMMARY (source of truth: the abstract)

The system securely collects, stores, manages and verifies digital and physical crime evidence. Centralised databases and manual paperwork allow tampering, loss, manipulation and weak chain of custody. This system uses **blockchain, SHA-256 hashing, smart contracts and encrypted off-chain storage**.

When evidence is collected:
1. The system generates a **unique Evidence ID** and a **SHA-256 hash** of the file.
2. **Metadata** (collection date, time, location, investigator details, transfer history) is recorded on a **permissioned blockchain**.
3. **Smart contracts** handle evidence registration, access permissions, ownership (custody) transfers and verification.
4. The actual files (CCTV footage, photographs, documents, audio, forensic reports) go to **encrypted off-chain storage**. Only the hash, metadata and storage ID go on-chain.

Outcome: transparent evidence tracking, tamper detection, role-based access control and an immutable audit trail across the investigation.

---

## 2. SCOPE (from the PPT "Scope" slide). Do not cross it.

**In scope**
- Evidence upload with hash generation
- Smart-contract custody tracking
- Role-based access: police, forensic lab, court (plus admin, investigation officer)
- Off-chain files, on-chain hashes
- Integrity verification and audit trail

**Out of scope (do NOT build)**
- Legal admissibility decisions
- AI-based forensic analysis (the "Analyse Evidence" use case is only a *status change plus an uploaded forensic report*, not ML)
- Physical evidence storage hardware
- Public blockchain deployment (no mainnet/testnet deployment)
- Full case-investigation workflow (a lightweight `case_ref` string is enough; no case management module)

If you are tempted to add something out of scope, stop and list it in `docs/FUTURE_WORK.md` instead.

---

## 3. ROLES AND PERMISSIONS

| Role | Can do |
|---|---|
| **Police Officer** | Register evidence, upload files, request/accept custody transfer, view own and assigned evidence, view history |
| **Investigation Officer** | Everything a police officer can, plus view access logs for assigned cases |
| **Forensic Expert (Lab)** | Receive custody, mark Under Analysis, upload forensic report, return custody, verify integrity |
| **Court / Judge** | Read-only on evidence submitted to court, run integrity verification, view history and reports, mark Presented |
| **Admin** | Manage users and roles, view the full audit log, archive evidence. **Cannot** modify or delete evidence records or chain data |

Rules: no role can edit or delete an on-chain record. Corrections are made by appending a new event. Enforce the role matrix in **both** the smart contract and the backend API. Write a test for every cell of the matrix.

---

## 4. MODULES (from the abstract, "Main modules"). Implement all nine.

1. **User Authentication**: secure login for police, forensic, admin, court. JWT access plus refresh tokens, password hashing (argon2 or bcrypt), account lockout after repeated failures, logout/token revocation.
2. **Evidence Registration**: unique ID, description, timestamp, location, investigator details, `case_ref`, evidence type.
3. **Evidence Upload**: CCTV/video, images, audio, documents, forensic reports. Validate type and size (configurable limit), stream large files, never trust the client MIME type.
4. **Cryptographic Hash Generation**: SHA-256 computed **server-side** on the original bytes (streamed). Show the hash to the user.
5. **Blockchain Evidence Storage**: write metadata plus hash plus storage ID to the ledger and return the **transaction ID** as a receipt.
6. **Smart Contract Management**: registration, access approval, transfer tracking, verification, status transitions.
7. **Chain-of-Custody Tracking**: chronological record of collection, access, transfer and examination, with timestamps and user details.
8. **Evidence Verification**: recompute the hash of the stored file (decrypt first) and compare with the on-chain hash. Report **Intact** or **Tampered** and log the verification itself on-chain.
9. **Investigation Reports**: evidence history, access logs and verification reports, exportable as **PDF and CSV**, with the evidence ID, hashes, tx IDs and timestamps.

---

## 5. TECH STACK (decisions already made; do not change without writing an ADR)

The abstract lists options ("X / Y"). Use these choices:

| Layer | Choice | Reason |
|---|---|---|
| Frontend | **React + Vite + TypeScript**, plain CSS or Tailwind | abstract: HTML/CSS/JS/React |
| Backend | **Python Flask** (Blueprints, Flask-JWT-Extended, Marshmallow/Pydantic validation) | abstract: Flask/Django |
| Blockchain | **Solidity contracts on a permissioned Ethereum-compatible network**: Hardhat local node for dev/demo; design must be portable to Hyperledger Besu | runs on a 16 GB laptop; Fabric is too heavy for the demo |
| Smart contracts | **Solidity 0.8.x + OpenZeppelin AccessControl**, tests in Hardhat (Mocha/Chai) | abstract: Solidity/Chaincode |
| Database | **PostgreSQL** (SQLite allowed in dev through SQLAlchemy config), Alembic migrations | abstract: MySQL/PostgreSQL |
| Cryptography | **SHA-256** (hashlib) for integrity, **AES-256-GCM** (cryptography library) for file encryption | abstract |
| Auth | **JWT + RBAC** | abstract |
| Off-chain storage | `StorageProvider` interface with two adapters: **LocalEncryptedStorage** (default) and **IPFSStorage** (optional, via Kubo HTTP API) | PPT architecture slide shows IPFS; the interface keeps the demo easy |
| Packaging | Docker Compose (db, node, backend, frontend, optional ipfs) plus a no-Docker run path | Windows laptop friendly |

**Known inconsistency to resolve (add it to `docs/DECISIONS.md`):** the PPT deployment diagram labels the application server "REST API (Node.js)", but the abstract says Flask/Django. Use **Flask**. Tell me to update the PPT deployment slide to "REST API (Flask)" and list this in the final report.

Design rule for hashes: the on-chain hash is the SHA-256 of the **original plaintext file**. Also store the SHA-256 of the **ciphertext** in the database to detect storage-level corruption separately from content tampering. Verification must report which of the two checks failed.

---

## 6. ARCHITECTURE (matches PPT slide 10 and the UML slides)

Layers: **Users** → **Web App** → **Backend API** (hashing, encryption, auth) → **Smart Contracts** (register, transfer, verify) → **Blockchain Ledger** (hashes and custody events), with **Off-chain Encrypted Storage** beside the API and **Identity and Access** (roles) across the stack.

Deployment (PPT slide 15): Client devices (web/mobile-responsive) → HTTPS → Application server → transactions to a blockchain network of **three peer/validator identities: Police, Forensic Lab, Court** (consensus between them), and store/fetch file to the storage server. For the demo, run these as separate named accounts/nodes on the local network where feasible; otherwise simulate with three signer accounts and document the limitation.

### 6.1 Smart contract spec (`EvidenceRegistry.sol`)

Evidence status enum, exactly as in the PPT state chart:
`Collected → Registered → InCustody ⇄ InTransit`, `InCustody ⇄ UnderAnalysis`, `InCustody → Verified → Presented → Archived`, `InCustody → Tampered`. `Archived` and `Tampered` are terminal.

Data structures (match the class diagram): `Evidence { evidenceId, sha256Hash, storageId, metadataURI/metadataHash, currentCustodian, status, createdAt }` and `CustodyRecord { fromUser, toUser, timestamp, action, note }`, with one Evidence having many CustodyRecords.

Functions (minimum): `registerEvidence(...)`, `requestTransfer(...)`, `acceptTransfer(...)`, `rejectTransfer(...)`, `markUnderAnalysis(...)`, `completeAnalysis(...)`, `verifyHash(evidenceId, candidateHash)`, `markPresented(...)`, `archive(...)`, `getEvidence(...)`, `getCustodyHistory(...)`, `grantRole/revokeRole` through AccessControl.
Events for every state change (they feed the audit trail). Revert with custom errors on invalid transitions, wrong role, wrong custodian, duplicate IDs. No deletion or overwrite of any field after registration except the status and custodian through the allowed transitions. No personal data on-chain (use user IDs or addresses, not names).
Gas/size: keep it simple and readable. Add NatSpec comments.

### 6.2 Backend API (REST, versioned `/api/v1`)

Auth: `POST /auth/login`, `/auth/refresh`, `/auth/logout`.
Users (admin): `GET/POST /users`, `PATCH /users/{id}/role`, `PATCH /users/{id}/status`.
Evidence: `POST /evidence` (multipart), `GET /evidence`, `GET /evidence/{id}`, `GET /evidence/{id}/download` (authorised and logged), `GET /evidence/{id}/history`.
Custody: `POST /evidence/{id}/transfer`, `/transfer/accept`, `/transfer/reject`, `/analysis/start`, `/analysis/complete`.
Verification: `POST /evidence/{id}/verify` (optionally with an uploaded candidate file).
Reports: `GET /reports/evidence/{id}?format=pdf|csv`, `GET /reports/access-log`, `GET /reports/verification/{id}`.
Audit: `GET /audit` (admin).
Health: `GET /health` (API, DB, chain, storage status).
Use consistent error JSON, pagination, input validation, OpenAPI/Swagger at `/docs`.
Every **read/download/transfer/verify** action must be logged to the audit log, and significant ones anchored on-chain as events.

### 6.3 Database (PostgreSQL)

Tables at minimum: `users`, `evidence`, `custody_events` (mirror of chain events for fast queries), `access_logs`, `verification_logs`, `reports`, `refresh_tokens`. The DB is a **cache and index**. The chain is the **source of truth** for hashes, custody and status. Provide a `reconcile` command that compares DB and chain and reports any drift.

---

## 7. FRONTEND REQUIREMENTS

Dark, modern, "cyber-forensics" aesthetic (dark background, cyan/green accent, monospace for hashes and IDs), responsive down to phone width, accessible contrast, keyboard navigable. Pages:

1. **Login** (role shown after login)
2. **Dashboard** (role-specific): counts by status, recent activity, pending transfers
3. **Register Evidence**: form plus drag-and-drop upload, live progress, shows the SHA-256 and the on-chain receipt (tx ID, block, timestamp)
4. **Evidence List**: search and filter by status, type, case_ref, date
5. **Evidence Detail**: metadata, hash, status badge, **custody timeline** (vertical, chronological), access log, actions allowed for the role
6. **Transfer Custody**: pick a recipient, note, accept/reject inbox
7. **Verify Integrity**: upload or select a file, see a big Intact / Tampered result with both hashes side by side and the on-chain tx reference
8. **Reports**: generate and download PDF/CSV
9. **Admin**: user management, audit log viewer
10. A **Tamper Demo** page (admin or demo mode only): flips one byte of a stored file so the audience can watch verification flip to "Tampered". Guard it behind `DEMO_MODE=true` and label it clearly.

Show friendly loading, empty and error states. Never show raw stack traces.

---

## 8. SECURITY AND QUALITY RULES (non-negotiable)

1. No secrets in git. Use `.env` plus `.env.example`; keys and the AES master key come from env/secret store. Provide a key-generation script.
2. Per-file random 96-bit nonce for AES-GCM; store the nonce with the ciphertext; never reuse.
3. Validate every input; parameterised queries only (SQLAlchemy); output-encode in the UI.
4. CORS locked to configured origins; security headers; rate limiting on auth and upload endpoints; upload size and type limits; filename sanitisation and path-traversal protection.
5. Least privilege: every endpoint declares required roles; default deny.
6. Passwords never logged; tokens short-lived; refresh tokens rotated.
7. Every state-changing action: validated → authorised → executed on-chain → persisted → audited. If the chain write fails, roll back the DB change and the stored file, and return a clear error. Never leave half-registered evidence.
8. Idempotency for uploads (client request key) to avoid duplicate registration.
9. Time: use UTC everywhere, ISO-8601; display in the user's locale in the UI.
10. Type hints and docstrings on backend code, strict TypeScript on the frontend, linters and formatters (ruff/black, eslint/prettier) configured and passing.
11. No dead code, no TODO stubs left silently. Any incomplete item must appear in `docs/TASKS.md` as open.
12. Do not invent capabilities. If something cannot be done (for example a real multi-organisation network on one laptop), say so in the docs.

---

## 9. TESTING AND EVALUATION (PPT objective 5: "Evaluate tamper detection, latency and access control")

- **Smart contract tests**: every function, every role, every valid and invalid state transition, event emission, duplicate IDs. Target ≥ 90% coverage.
- **Backend tests** (pytest): auth, RBAC matrix, upload → hash → encrypt → chain → DB happy path, rollback on chain failure, verification Intact and Tampered, report generation.
- **Frontend tests**: key flows (login, register, verify) with Vitest/Testing Library; one Playwright E2E that runs register → transfer → analyse → verify → report.
- **Tamper detection experiment**: script that registers N files, mutates 1 byte / truncates / swaps file / replaces with same-size file, and records detection rate (expect 100%). Output a table into `docs/EVALUATION.md`.
- **Latency benchmark**: time for hash, encrypt, chain write, confirm, verify at several file sizes (1 MB, 10 MB, 100 MB). Output a table and a chart image.
- **Access-control test report**: matrix of role × action with expected vs actual result.
- CI workflow (GitHub Actions) running lint, tests and contract tests on every push.

---

## 10. DELIVERABLES AND REPO STRUCTURE

```
blockchain-crime-evidence/
├── PROMPT.md                 # this prompt (unchanged)
├── CLAUDE.md                 # agent rules + md-update rules (section 12)
├── README.md
├── CHANGELOG.md
├── .env.example
├── docker-compose.yml
├── contracts/                # Solidity, Hardhat config, tests, deploy scripts
├── backend/                  # Flask app, migrations, tests
├── frontend/                 # React + Vite app, tests
├── storage/                  # local encrypted storage (gitignored)
├── scripts/                  # keygen, seed, reconcile, tamper-experiment, benchmark
├── diagrams/                 # PlantUML sources + exported PNG/SVG for the 6 UML diagrams
└── docs/
    ├── ARCHITECTURE.md
    ├── API.md
    ├── SMART_CONTRACTS.md
    ├── DATABASE.md
    ├── SECURITY.md
    ├── TESTING.md
    ├── EVALUATION.md
    ├── UML.md
    ├── DEPLOYMENT.md
    ├── USER_GUIDE.md
    ├── DECISIONS.md          # ADR log
    ├── TASKS.md              # phase checklist, live status
    ├── FUTURE_WORK.md
    └── VIVA_QA.md
```

Also generate:
- **Seed data**: demo users for each role (clearly fake, with documented demo passwords for `DEMO_MODE` only) and 5 sample evidence items covering every status.
- **UML sources** in `diagrams/` (PlantUML) for the six diagrams in the PPT (use case, class, sequence, activity, deployment, state chart), **updated to match the real code**, not just copied. Use case actors: Police Officer, Forensic Lab, Court/Judge, Admin. Use cases: Register Evidence (includes Generate Hash), Transfer Custody, Analyse Evidence, Verify Integrity, Manage Users.
- **One-command start** (`docker compose up`) and a no-Docker path for Windows (PowerShell steps).
- **Demo script** in `docs/USER_GUIDE.md`: a 5-minute walkthrough (register → transfer → lab analysis → court verify → tamper demo → report).

---

## 11. PHASED PLAN. Complete, verify and document each phase before the next.

| Phase | Work | Exit check |
|---|---|---|
| 1 | Repo scaffold, tooling, CLAUDE.md, empty docs with headings, `.env.example`, CI skeleton | lint passes, `docs/TASKS.md` created |
| 2 | Smart contract + Hardhat tests + deploy script | all contract tests green, coverage report |
| 3 | Backend: models, migrations, auth, RBAC, storage provider, hashing and AES | pytest green for these modules |
| 4 | Evidence flow: upload → hash → encrypt → chain → DB, transfers, analysis, verification, audit | end-to-end API test green, rollback test green |
| 5 | Reports (PDF/CSV), reconcile script, health endpoint, OpenAPI docs | reports open and contain correct data |
| 6 | Frontend pages and flows | Playwright E2E green, responsive check |
| 7 | Evaluation scripts, benchmarks, tamper experiment, access-control report | `docs/EVALUATION.md` filled with real measured numbers |
| 8 | Hardening, docs pass, UML regeneration, viva Q&A, final report | all checklists in section 13 are ticked |

After each phase: run the tests, update docs (section 12), tick `docs/TASKS.md`, add a `CHANGELOG.md` entry, and give me a **3-line summary**.

---

## 12. DOCUMENTATION RULES: EVERYTHING GOES INTO ITS RESPECTIVE .MD FILE

Create `CLAUDE.md` at the start containing these rules, and obey them on **every** change. A task is **not done** until its docs are updated in the same change.

| If you change… | Update this file |
|---|---|
| Project setup, run commands, env vars, prerequisites | `README.md`, `docs/DEPLOYMENT.md`, `.env.example` |
| Components, data flow, layers, folder structure | `docs/ARCHITECTURE.md` (and `README.md` structure section) |
| A REST endpoint, request/response, error code | `docs/API.md` (and the OpenAPI spec) |
| A smart-contract function, event, role, state transition | `docs/SMART_CONTRACTS.md`, `diagrams/` state + class diagrams, `docs/UML.md` |
| Tables, columns, indexes, migrations | `docs/DATABASE.md` |
| Auth, encryption, key handling, rate limits, headers, threat notes | `docs/SECURITY.md` |
| Tests, coverage, how to run them | `docs/TESTING.md` |
| Benchmarks, experiments, measured results | `docs/EVALUATION.md` (real numbers only, with date and machine specs) |
| Any UML-relevant behaviour | `diagrams/*.puml` and `docs/UML.md` (regenerate the images) |
| A technology or design decision, or a deviation from this prompt | `docs/DECISIONS.md` (ADR: context, decision, alternatives, consequences) |
| Phase progress, open items, blockers | `docs/TASKS.md` |
| Anything user-visible, release-worthy | `CHANGELOG.md` (Keep-a-Changelog format, newest on top) |
| UI behaviour, screens, roles | `docs/USER_GUIDE.md` |
| Ideas that are out of scope | `docs/FUTURE_WORK.md` |
| Questions an examiner could ask | `docs/VIVA_QA.md` |

Documentation standards:
- Each `.md` starts with a one-line purpose, a "Last updated" date and the related files.
- Keep a single source of truth: link to other docs instead of duplicating content.
- Every command in the docs must have been run by you and work. Mark unverified commands clearly.
- When code and docs disagree, fix the docs in the same change; never leave drift.
- Before declaring a phase done, run a **docs consistency check**: endpoints in `API.md` match the code, contract functions in `SMART_CONTRACTS.md` match the ABI, env vars in `README.md` match `.env.example`, and the UML matches the contract and models. List what you checked.

---

## 13. FINAL ACCEPTANCE CHECKLIST (tick every item with evidence)

- [ ] All 9 abstract modules implemented and demonstrable
- [ ] Out-of-scope items not built; deviations recorded in `docs/DECISIONS.md`
- [ ] Role matrix enforced in contract **and** API, with tests for each cell
- [ ] Registering evidence returns a SHA-256 hash and an on-chain tx receipt
- [ ] Files are AES-256-GCM encrypted at rest; nothing but hashes and metadata on-chain
- [ ] Verification correctly reports Intact vs Tampered, and the tamper demo works live
- [ ] Custody timeline complete and chronological for every evidence item
- [ ] PDF and CSV reports generate correct data
- [ ] Failed chain write leaves no orphan file or DB row
- [ ] All tests, linters and CI green; contract coverage ≥ 90%
- [ ] Evaluation (tamper detection, latency, access control) has real measured results
- [ ] Six UML diagrams regenerated from the final design
- [ ] Every doc in section 10 exists, is current, and passes the docs consistency check
- [ ] `docker compose up` and the Windows no-Docker path both start the full system
- [ ] No secrets committed; `.env.example` complete

---

## 14. HOW TO WORK AND REPORT

1. Start by reading this prompt fully. Then post a short plan: any questions (ask only if blocking; otherwise state your assumption and proceed), the assumptions you will make, and the phase list.
2. Commit in small, meaningful steps (Conventional Commits). One concern per commit, docs included.
3. Prefer boring, standard, well-documented libraries. Explain non-obvious choices in `docs/DECISIONS.md`.
4. When blocked or when a requirement conflicts with another, stop, state the conflict and your recommended resolution, and continue with it unless I object.
5. At the end give me a **final report**: what was built, how to run the demo, test and benchmark results, deviations and open items, and a list of PPT slides that need updating (at minimum: slide 15 "Node.js" → "Flask", slide 1 placeholder "Your Name | Department | College", and any UML slide whose diagram changed).

Begin with Phase 1.
