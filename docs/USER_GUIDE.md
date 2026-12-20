# User Guide & 5-Minute Viva Demo Script

Purpose: Role-by-role UI guide, demo credentials (`DEMO_MODE=true` only), and step-by-step 5-minute live demonstration script.  
Last updated: 2026-12-16  
Related files: [docs/DEPLOYMENT.md](./DEPLOYMENT.md), [docs/VIVA_QA.md](./VIVA_QA.md), [scripts/seed.py](../scripts/seed.py)

---

## 1. Seeded Demo Accounts (`DEMO_MODE=true` Only)

| Role | Username | Demo Password | Hardhat Signer Address |
|---|---|---|---|
| Police Officer | `police1` | `DemoPolice!2026` | `0x70997970C51812dc3A010C7d01b50e0d17dc79C8` |
| Investigation Officer | `investigator1` | `DemoInvest!2026` | `0x15d34AAf54267DB7D7c367839AAf71A00a2C6A65` |
| Forensic Expert (Lab) | `forensic1` | `DemoForensic!2026` | `0x3C44CdDdB6a900fa2b585dd299e03d12FA4293BC` |
| Court / Judge | `court1` | `DemoCourt!2026` | `0x90F79bf6EB2c4f870365E785982E1f101E93b906` |
| System Admin | `admin` | `DemoAdmin!2026` | `0xf39Fd6e51aad88F6F4ce6aB8827279cffFb92266` |

> **Note**: These accounts and Hardhat keys are strictly for local demonstration when `DEMO_MODE=true` and `VITE_DEMO_MODE=true`.

## 2. 5-Minute Live Viva Demo Walkthrough

1. **Police Officer (`police1`) — Register Evidence (0:00–1:15)**
   - Click **Police Officer** quick-fill on `/login` → **Sign In**.
   - Open **Register Evidence** (`/register`), enter Case Ref (e.g., `FIR-2026-501`), Title, Location, and drop a file (e.g., `.mp4`, `.pdf`, or `.txt`).
   - Click **Register & Anchor On-Chain**. Highlight the **On-Chain Registration Receipt**: server-computed **Plaintext SHA-256**, **Transaction Hash**, and **Block Number**.
   - Click **Open Evidence Detail & Timeline** → under **Transfer Custody To**, select `Demo Forensic Expert (FSL) (forensic)` and click **Request Transfer** (`InCustody → InTransit`).

2. **Forensic Expert (`forensic1`) — Receive, Analyse & Return (1:15–2:30)**
   - **Logout** → sign in as **Forensic Lab** (`forensic1`).
   - Open **Transfer Custody** (`/transfers`) → view Pending Incoming Transfer → click **Accept** (`InTransit → InCustody`).
   - Open the Evidence Detail page → click **Mark Under Analysis** (`InCustody → UnderAnalysis`).
   - Attach an optional forensic lab PDF report and click **Complete Analysis & Return to Custody** (`UnderAnalysis → InCustody`).
   - Transfer custody to `Demo Court Judge (court)`.

3. **Court / Judge (`court1`) — Verify Integrity & Present (2:30–3:30)**
   - **Logout** → sign in as **Court / Judge** (`court1`).
   - Accept the incoming transfer in **Transfer Custody**.
   - Open **Verify Integrity** (`/verify`), select the evidence item, and click **Run Verification**. Show the green **VERIFICATION RESULT: INTACT** banner with matching ciphertext & plaintext SHA-256 hashes and the new on-chain verification transaction hash.
   - Open the Evidence Detail page → click **Mark Presented** (`Verified → Presented`).

4. **Reports Export (3:30–4:00)**
   - Open **Reports** (`/reports`), select the evidence item, and download **Evidence PDF** or **Evidence CSV** showing full metadata, hashes, transaction hashes, and chronological custody timeline.

5. **Tamper Demo (`DEMO_MODE=true`) — Live Breach Detection (4:00–5:00)**
   - Open **Tamper Demo** (`/demo-tamper`), choose `EVD-2026-0001` (or any non-archived item), and click **Flip 1 Byte in Encrypted File**.
   - Switch to **Verify Integrity** (`/verify`) as Forensic/Court and run verification on that item → observe the red **VERIFICATION RESULT: TAMPERED** alert showing `Ciphertext Check: FAIL` and `Plaintext Check: FAIL`, with the status locked to terminal `Tampered` on-chain.
