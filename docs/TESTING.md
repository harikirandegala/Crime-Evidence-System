# Testing & Verification Guide

Purpose: Documents test suites, coverage targets, linters, and commands across smart contracts, backend, and frontend.  
Last updated: 2026-12-16  
Related files: [docs/EVALUATION.md](./EVALUATION.md), [docs/TASKS.md](./TASKS.md)

---

## 1. Test Suites Overview

- **Smart Contracts (`contracts/`)**: Hardhat (Mocha/Chai) + `solidity-coverage` (target ≥ 90% coverage).
- **Backend (`backend/`)**: `pytest` covering auth, RBAC matrix, hashing/encryption, upload → chain → DB happy path, rollback on chain failure, verification, and reports.
- **Frontend (`frontend/`)**: Vitest + React Testing Library unit tests, plus Playwright E2E walkthrough.
- **Linters & Formatters**: `ruff` + `black` (Python), `eslint` + `prettier` + `tsc --noEmit` (TypeScript/Solidity).

## 2. Verified Commands

### Smart Contracts (Verified Phase 2)
```powershell
cd contracts
npm run lint
npx hardhat test
npx hardhat coverage
npx hardhat run scripts/deploy.js
```
Latest measured coverage (`EvidenceRegistry.sol`): **100% Statements, 93.75% Branches, 100% Functions, 99.14% Lines** (12/12 Mocha/Chai tests passing).

### Backend Lint & Pytest (Verified Phase 5)
```powershell
cd backend
..\.venv\Scripts\ruff.exe check .
..\.venv\Scripts\black.exe --check .
..\.venv\Scripts\pytest.exe -v
```
Phase 5 suite: **14/14 pytest cases passing** (`test_auth_and_users.py`, `test_crypto_and_storage.py`, `test_evidence_flow.py`, `test_reports_health_reconcile.py`), verifying PDF/CSV generation, `/api/v1/health`, Swagger `/docs` + `/apispec.json`, and `scripts/reconcile.py` drift detection.

### Frontend Lint, Unit Tests & E2E (Verified Phase 6)
```powershell
cd frontend
npm run lint
npm run typecheck
npm test -- --run
npm run build
npx playwright test --reporter=list
```
Phase 6 suite: **3/3 Vitest unit tests** (`src/App.test.tsx`), **1/1 Playwright E2E** (`e2e/evidence.spec.ts`) passing against live Hardhat + Flask + React (`4.3s`), `eslint` and `tsc --noEmit` passing with zero errors.

### Evaluation Scripts (Verified Phase 7)
```powershell
.\.venv\Scripts\python.exe scripts\tamper_experiment.py
.\.venv\Scripts\python.exe scripts\benchmark.py
.\.venv\Scripts\python.exe scripts\access_control_report.py
```
See [docs/EVALUATION.md](./EVALUATION.md) for measured tamper detection (`100%`, `20/20`), `1 MB` / `10 MB` / `100 MB` latency benchmarks, and `45/45` RBAC matrix results.
