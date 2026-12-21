# Blockchain-Based Crime Evidence Management System

Purpose: Project overview, quickstart instructions, repository layout, and environment variable reference.  
Last updated: 2026-12-16  
Related files: [CLAUDE.md](./CLAUDE.md), [docs/ARCHITECTURE.md](./docs/ARCHITECTURE.md), [docs/DEPLOYMENT.md](./docs/DEPLOYMENT.md), [.env.example](./.env.example)

> **Permissioned Blockchain Chain-of-Custody & Encrypted Off-Chain Evidence Platform**

---

## Overview

A tamper-evident crime evidence management platform combining **server-side SHA-256 hashing**, **AES-256-GCM encrypted off-chain storage**, a **Flask REST API with RBAC**, and **Solidity smart contracts (`EvidenceRegistry.sol`)** on a permissioned EVM ledger (Hardhat local node / portable to Hyperledger Besu).

Only cryptographic hashes, storage identifiers, and custody transition metadata live on-chain; actual evidence files (CCTV footage, images, audio, documents, forensic reports) remain encrypted off-chain.

## Repository Structure

```
.
├── PROMPT.md                 # Master specification prompt (unchanged)
├── CLAUDE.md                 # Agent engineering & documentation rules
├── README.md                 # This file
├── CHANGELOG.md              # Release & phase changelog
├── .env.example              # Environment variable template
├── docker-compose.yml        # Multi-service container orchestration (db, node, backend, frontend, optional ipfs)
├── contracts/                # Solidity contracts, Hardhat config, tests, deploy scripts, Dockerfile
├── backend/                  # Python Flask API, SQLAlchemy models, Alembic migrations, pytest suite, Dockerfile
├── frontend/                 # React + Vite + TypeScript cyber-forensics UI, Vitest + Playwright E2E, Dockerfile
├── storage/                  # Local AES-256-GCM encrypted off-chain storage (gitignored)
├── scripts/                  # keygen, seed, reconcile, tamper_experiment, benchmark, access_control_report, render_diagrams
├── diagrams/                 # PlantUML sources + exported SVG/PNG for the 6 UML diagrams
└── docs/                     # Full engineering, API, security, evaluation, deployment, user guide & viva documentation
```

## Quickstart

### Windows (PowerShell, No Docker — Verified)
1. Install dependencies & generate `.env`:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
   .\.venv\Scripts\python.exe scripts\keygen.py --write-env
   cd contracts; npm install; cd ..\frontend; npm install; cd ..
   ```
2. Start Hardhat node (`cd contracts; npx hardhat node --hostname 127.0.0.1 --port 8545`), deploy & seed (`npx hardhat run scripts/deploy.js --network localhost`, `alembic upgrade head`, `python scripts/seed.py`).
3. Start Flask (`cd backend; ..\.venv\Scripts\python.exe wsgi.py`) and Vite (`cd frontend; npm run dev`).
4. Open `http://127.0.0.1:5173` (or `http://127.0.0.1:5000/docs` for Swagger UI).

### Docker Compose
```powershell
docker compose up --build
```
See [docs/DEPLOYMENT.md](./docs/DEPLOYMENT.md) for full details and optional `--profile ipfs`.

## Environment Variables

All configuration is read from `.env` (see [.env.example](./.env.example)).

| Variable | Description | Default / Example |
|---|---|---|
| `FLASK_ENV` | Flask environment (`development` / `production` / `testing`) | `development` |
| `SECRET_KEY` | Flask session/app secret | Generated via `scripts/keygen.py` |
| `JWT_SECRET_KEY` | Signing secret for JWT access/refresh tokens | Generated via `scripts/keygen.py` |
| `JWT_ACCESS_TOKEN_EXPIRES_SECONDS` | Access token TTL in seconds | `900` |
| `JWT_REFRESH_TOKEN_EXPIRES_SECONDS` | Refresh token TTL in seconds | `604800` |
| `DEMO_MODE` | Enables demo seed helpers & Tamper Demo UI (`true`/`false`) | `true` |
| `AUTO_SEED` | Auto-seeds demo accounts when DB is empty & `DEMO_MODE=true` | `false` |
| `CORS_ORIGINS` | Comma-separated allowed frontend origins | `http://localhost:5173,http://127.0.0.1:5173` |
| `LOG_LEVEL` | Application log level | `INFO` |
| `MAX_UPLOAD_MB` | Maximum evidence upload size in MiB | `100` |
| `ALLOWED_EXTENSIONS` | Permitted upload file extensions | `mp4,avi,mov,mkv,jpg,jpeg,png,webp,wav,mp3,pdf,txt,json,csv` |
| `RATE_LIMIT_STORAGE_URI` | Flask-Limiter backend URI | `memory://` |
| `MAX_FAILED_LOGINS` | Failed attempts before account lockout | `5` |
| `LOCKOUT_MINUTES` | Account lockout duration in minutes | `15` |
| `DATABASE_URL` | SQLAlchemy connection string (PostgreSQL or SQLite dev) | `sqlite:///./evidence_dev.db` |
| `AES_MASTER_KEY` | 64-char hex (256-bit) master encryption key | Generated via `scripts/keygen.py` |
| `STORAGE_PROVIDER` | Off-chain storage adapter (`local` or `ipfs`) | `local` |
| `LOCAL_STORAGE_PATH` | Directory for encrypted off-chain blobs | `./storage` |
| `IPFS_API_URL` | Kubo IPFS HTTP API endpoint (when `STORAGE_PROVIDER=ipfs`) | `http://127.0.0.1:5001` |
| `CHAIN_RPC_URL` | JSON-RPC URL for permissioned EVM node | `http://127.0.0.1:8545` |
| `CHAIN_ID` | EVM Chain ID (`31337` for Hardhat) | `31337` |
| `EVIDENCE_CONTRACT_ADDRESS` | Deployed `EvidenceRegistry` contract address | Populated on deploy |
| `DEPLOYER_PRIVATE_KEY` | Signer key used for contract deployment (local demo only) | Hardhat account #0 |
| `ADMIN_PRIVATE_KEY` | Admin validator/signer key (local demo only) | Hardhat account #0 |
| `POLICE_PRIVATE_KEY` | Police peer signer key (local demo only) | Hardhat account #1 |
| `FORENSIC_PRIVATE_KEY` | Forensic Lab peer signer key (local demo only) | Hardhat account #2 |
| `COURT_PRIVATE_KEY` | Court peer signer key (local demo only) | Hardhat account #3 |
| `INVESTIGATOR_PRIVATE_KEY` | Investigation Officer signer key (local demo only) | Hardhat account #4 |
| `VITE_API_BASE_URL` | Frontend API base URL (local Vite dev) | `http://127.0.0.1:5000/api/v1` |
| `DOCKER_VITE_API_BASE_URL` | Frontend API base URL inside Docker Nginx proxy | `/api/v1` |
| `VITE_API_HOST` | Render backend hostname fallback | Unset locally |
| `VITE_API_ORIGIN` | Render backend full external URL (`RENDER_EXTERNAL_URL`) | Unset locally |
| `VITE_DEMO_MODE` | Enables Tamper Demo route in UI (`true`/`false`) | `true` |
| `SITE_ADDRESS` | Caddy live server address (domain for auto-HTTPS or `:80`) | `:80` |

## Documentation Index

- [Architecture](./docs/ARCHITECTURE.md)
- [API Reference](./docs/API.md)
- [Smart Contracts](./docs/SMART_CONTRACTS.md)
- [Database Schema](./docs/DATABASE.md)
- [Security Model](./docs/SECURITY.md)
- [Testing Guide](./docs/TESTING.md)
- [Evaluation & Benchmarks](./docs/EVALUATION.md)
- [UML Diagrams](./docs/UML.md)
- [Deployment Guide](./docs/DEPLOYMENT.md)
- [User & Demo Guide](./docs/USER_GUIDE.md)
- [Architecture Decision Records](./docs/DECISIONS.md)
- [Phase & Task Tracker](./docs/TASKS.md)
- [Future Work (Out of Scope)](./docs/FUTURE_WORK.md)
- [Viva Q&A Preparation](./docs/VIVA_QA.md)
