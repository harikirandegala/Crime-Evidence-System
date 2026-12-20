# Deployment & Run Guide

Purpose: Step-by-step instructions to run the full stack natively on Windows (PowerShell) or via Docker Compose.  
Last updated: 2026-12-16  
Related files: [README.md](../README.md), [.env.example](../.env.example), [docker-compose.yml](../docker-compose.yml), [docs/USER_GUIDE.md](./USER_GUIDE.md)

---

## 1. Prerequisites

- **Windows No-Docker Path (Verified)**: Node.js >= 20 (`v24.16.0` tested), Python 3.12+, Git.
- **Docker Path**: Docker Desktop / Docker Compose v2+.

## 2. Windows No-Docker Path (PowerShell — Verified End-to-End)

### Step 1: Environment & Dependencies (One-Time Setup)
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\.venv\Scripts\python.exe scripts\keygen.py --write-env

cd contracts
npm install
cd ..\frontend
npm install
cd ..
```

### Step 2: Terminal 1 — Start Local Permissioned EVM Node
```powershell
cd contracts
npx hardhat node --hostname 127.0.0.1 --port 8545
```

### Step 3: Terminal 2 — Deploy Contract, Run Migrations & Seed Demo Data
```powershell
cd contracts
npx hardhat run scripts/deploy.js --network localhost
cd ..\backend
..\.venv\Scripts\alembic.exe upgrade head
cd ..
.\.venv\Scripts\python.exe scripts\seed.py
.\.venv\Scripts\python.exe scripts\reconcile.py
```

### Step 4: Terminal 3 — Start Flask REST API (`http://127.0.0.1:5000`)
```powershell
cd backend
..\.venv\Scripts\python.exe wsgi.py
```
- Swagger / OpenAPI Docs: `http://127.0.0.1:5000/docs`
- Health Check: `http://127.0.0.1:5000/api/v1/health`

### Step 5: Terminal 4 — Start React Frontend (`http://127.0.0.1:5173`)
```powershell
cd frontend
npm run dev
```

## 3. Docker Compose Path (Verified)

Ensure `.env` has been generated (`python scripts/keygen.py --write-env`), then run from the repository root:

```powershell
cd <repo-root>
docker compose up --build
```

In a second terminal, seed the 5 demo user accounts and 5 sample evidence items into the running Docker PostgreSQL + Hardhat containers:

```powershell
$env:DATABASE_URL="postgresql+psycopg://evidence:evidence@127.0.0.1:5432/evidence_db"
$env:EVIDENCE_CONTRACT_ADDRESS=(Invoke-RestMethod http://127.0.0.1:5000/api/v1/health).components.blockchain.contract_address
.\.venv\Scripts\python.exe scripts\seed.py
.\.venv\Scripts\python.exe scripts\reconcile.py
```

Optional IPFS Kubo storage profile:

```powershell
# Set STORAGE_PROVIDER=ipfs and IPFS_API_URL=http://ipfs:5001 in .env
docker compose --profile ipfs up --build
```

> **Verification Note**: Confirmed live with `docker compose up --build` (`db-1` PostgreSQL 16 healthy, `node-1` Hardhat healthy with `EvidenceRegistry` deployed at `0x5FbDB2315678afecb367f032d93F642f64180aa3`, `backend-1` Alembic `9abeae399108` migrated & Flask `/api/v1/health` returning `"status": "ok"`, `frontend-1` Nginx serving port `5173`).
