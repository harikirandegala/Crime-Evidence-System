# CLAUDE.md — Agent Engineering & Documentation Rules

Purpose: Canonical engineering, security, scope, and documentation rules for the Blockchain-Based Crime Evidence Management System.  
Last updated: 2026-12-16  
Related files: [PROMPT.md](./PROMPT.md), [docs/TASKS.md](./docs/TASKS.md), [docs/DECISIONS.md](./docs/DECISIONS.md)

---

## 1. Project Context

- **Project**: Blockchain-Based Crime Evidence Management System (Permissioned EVM Chain-of-Custody & Encrypted Off-Chain Evidence Platform).
- **Source of truth**: `PROMPT.md`. Do not deviate without recording an ADR in `docs/DECISIONS.md`.
- **Work style**: Complete and verify each phase in `docs/TASKS.md` before starting the next. Never claim something works without running it.

## 2. Scope Guardrails

- **In scope**: Evidence upload + server-side SHA-256 hashing, AES-256-GCM off-chain encrypted storage (`LocalEncryptedStorage` + optional `IPFSStorage`), Solidity smart-contract custody tracking (`EvidenceRegistry.sol`), 5-role RBAC (Police Officer, Investigation Officer, Forensic Expert, Court/Judge, Admin), integrity verification, PDF/CSV reports, audit trail.
- **Out of scope (DO NOT BUILD)**: Legal admissibility decisions, AI/ML forensic analysis, physical evidence hardware, public mainnet/testnet deployment, full case-management workflow (only a lightweight `case_ref` string). List any out-of-scope ideas in `docs/FUTURE_WORK.md`.

## 3. Non-Negotiable Security & Quality Rules

1. **No secrets in git**: Use `.env` (gitignored) and `.env.example`. Keys come from env; provide `scripts/keygen.py`.
2. **AES-256-GCM**: Per-file random 96-bit nonce stored alongside ciphertext; never reuse nonces. Store both plaintext SHA-256 (on-chain + DB) and ciphertext SHA-256 (DB only).
3. **Input validation & SQL safety**: Validate all inputs (Pydantic/Marshmallow); parameterised SQLAlchemy queries only; output-encode in UI.
4. **Hardening**: Strict CORS origins, security headers, rate limiting on auth/upload, upload size/extension/magic-byte validation, filename sanitisation, path-traversal protection.
5. **Least privilege**: Every endpoint and smart-contract function enforces explicit role checks; default deny.
6. **Auth hygiene**: Passwords hashed with Argon2/bcrypt, never logged; short-lived JWT access tokens + rotated refresh tokens with revocation.
7. **Atomic state transitions**: Validate → authorise → execute on-chain → persist DB → audit. If the chain write fails, roll back DB and delete stored file. Never leave orphan files or DB rows.
8. **Idempotency**: Support client idempotency key on evidence uploads to prevent duplicate registration.
9. **Time**: Store and transmit UTC ISO-8601 everywhere; render user-local time in UI.
10. **Code quality**: Type hints + docstrings in Python; strict TypeScript in frontend; NatSpec in Solidity; ruff/black, eslint/prettier, and tests passing.
11. **No silent stubs**: No dead code or silent TODOs. Any open item must be tracked in `docs/TASKS.md`.
12. **Honesty**: Never invent capabilities or fabricate benchmark/test numbers.

## 4. Documentation Rules (Mandatory on Every Change)

A task is **not done** until its docs are updated in the same change.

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
| Any UML-relevant behaviour | `diagrams/*.puml` and `docs/UML.md` (regenerate images) |
| A technology or design decision, or a deviation from `PROMPT.md` | `docs/DECISIONS.md` (ADR: context, decision, alternatives, consequences) |
| Phase progress, open items, blockers | `docs/TASKS.md` |
| Anything user-visible, release-worthy | `CHANGELOG.md` (Keep-a-Changelog format, newest on top) |
| UI behaviour, screens, roles | `docs/USER_GUIDE.md` |
| Ideas that are out of scope | `docs/FUTURE_WORK.md` |
| Questions an examiner could ask | `docs/VIVA_QA.md` |

## 5. Documentation Standards & Consistency Check

- Every `.md` file starts with:
  - A one-line `Purpose:` description
  - `Last updated: YYYY-MM-DD`
  - `Related files:` links
- Keep a single source of truth: link rather than duplicate.
- Every command in docs must be verified by running it (mark any unverified command clearly).
- Before marking any phase done, run a **docs consistency check**:
  1. Endpoints in `docs/API.md` match Flask Blueprints & OpenAPI spec.
  2. Contract functions/events/enums in `docs/SMART_CONTRACTS.md` match `EvidenceRegistry.sol` ABI.
  3. Env vars in `README.md` match `.env.example`.
  4. PlantUML diagrams in `diagrams/` and `docs/UML.md` match the contract and SQLAlchemy models.
  5. `docs/TASKS.md` and `CHANGELOG.md` reflect completed work.
