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

## 4. Deploying to a Live Cloud / VPS Server (Ubuntu + Docker Compose)

For any Linux VPS (AWS EC2, DigitalOcean Droplet, Azure VM, GCP Compute Engine, etc.), use the production overlay [docker-compose.prod.yml](../docker-compose.prod.yml) and [Caddyfile](../Caddyfile). It runs Flask behind **Gunicorn**, proxies `/api/` and `/docs` through Nginx (`VITE_API_BASE_URL=/api/v1` — no hardcoded `127.0.0.1`), hides `db` (`5432`) and `node` (`8545`) off the public internet, and terminates TLS automatically via Caddy.

1. **Provision Server & Open Firewall**
   - Ubuntu 24.04 LTS (2+ vCPU, 4 GB RAM minimum), Docker + Docker Compose v2 installed.
   - Open inbound ports `22` (SSH), `80` (HTTP), and `443` (HTTPS). Keep `5432`, `8545`, and `5000` closed externally.

2. **Clone & Generate Production Secrets**
   ```bash
   git clone https://github.com/harikirandegala/Crime-Evidence-System.git
   cd Crime-Evidence-System
   cp .env.example .env
   python3 scripts/keygen.py --write-env
   ```

3. **Configure Live Domain & Mode in `.env`**
   - Set `FLASK_ENV=production`, `DEMO_MODE=false` (or `true` only if demonstrating Tamper Demo), `VITE_DEMO_MODE=false`.
   - Set `SITE_ADDRESS=evidence.yourdomain.com` (Caddy provisions Let's Encrypt HTTPS automatically) or `:80` if using a raw IP.
   - Set `CORS_ORIGINS=https://evidence.yourdomain.com` (or `http://YOUR_SERVER_IP`).
   - Set strong `POSTGRES_PASSWORD` and update `DOCKER_DATABASE_URL` accordingly.

4. **Start the Production Stack & Initialize Database**
   ```bash
   docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
   # Optional (only if you want demo accounts/sample items on a demo server):
   docker compose exec backend python /app/scripts/seed.py --users-only
   ```

5. **Verify Live Health**
   ```bash
   curl -fsS https://evidence.yourdomain.com/api/v1/health
   ```

## 5. Deploying to Render (1-Click Blueprint)

The repository includes [render.yaml](../render.yaml) which provisions:
- `crime-evidence-db` (Render Managed PostgreSQL)
- `crime-evidence-chain` (Docker Hardhat EVM node bound to `$PORT`)
- `crime-evidence-api` (Docker Flask + Gunicorn API with `AUTO_SEED=true`)
- `crime-evidence-ui` (Render Static Site routed to `crime-evidence-api`)

### Steps on Render Dashboard
1. Sign in to [Render](https://dashboard.render.com) → **New +** → **Blueprint**.
2. Connect your GitHub repository (`Crime-Evidence-System`) on branch `main`.
3. Render automatically reads `render.yaml`, generates `SECRET_KEY`, `JWT_SECRET_KEY`, and `AES_MASTER_KEY`, links `DATABASE_URL` and `CHAIN_RPC_ORIGIN`, and deploys all 4 resources.
4. Wait for `crime-evidence-chain` and `crime-evidence-api` to turn **Live**, then open `https://crime-evidence-ui.onrender.com` (check `https://crime-evidence-api.onrender.com/api/v1/health`).

> **Render Free Tier Note**: Free web services spin down after 15 minutes of inactivity. Because Hardhat runs in memory and free containers use ephemeral `/tmp/evidence_storage`, a cold restart resets the local chain state while PostgreSQL persists. For a live demo after inactivity, wake the services and register fresh evidence during the walkthrough (or upgrade to persistent disks / external Hyperledger Besu RPC).
