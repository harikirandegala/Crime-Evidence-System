# UML Diagrams

Purpose: Index and explanation of the six PlantUML diagrams matching the implemented codebase, smart contract, and database models.  
Last updated: 2026-12-16  
Related files: [docs/ARCHITECTURE.md](./ARCHITECTURE.md), [docs/SMART_CONTRACTS.md](./SMART_CONTRACTS.md), [docs/DATABASE.md](./DATABASE.md), [scripts/render_diagrams.py](../scripts/render_diagrams.py)

---

All six diagrams live in `diagrams/` as PlantUML sources (`.puml`) with exported `.svg` and `.png` images generated via `python scripts/render_diagrams.py`.

## 1. Use Case Diagram
- Source: [use_case.puml](../diagrams/use_case.puml) · Image: [use_case.png](../diagrams/use_case.png)
- **Actors**: Police Officer, Investigation Officer (inherits Police), Forensic Lab, Court / Judge, Admin.
- **Key Use Cases**: Register Evidence (`<<include>>` Generate SHA-256 Hash and Encrypt & Store Off-Chain), Transfer Custody, Analyse Evidence, Verify Integrity, Mark Presented, Export Reports (PDF/CSV), View Access & Audit Logs, Manage Users, Archive Evidence.

## 2. Class Diagram
- Source: [class_diagram.puml](../diagrams/class_diagram.puml) · Image: [class_diagram.png](../diagrams/class_diagram.png)
- Models `EvidenceRegistry` (`EvidenceRegistry.sol`), `Evidence`, `CustodyRecord`, `User`, `ForensicReport`, `VerificationLog`, and the `StorageProvider` interface (`LocalEncryptedStorage`, `IPFSStorage`).

## 3. Sequence Diagram
- Source: [sequence_diagram.puml](../diagrams/sequence_diagram.puml) · Image: [sequence_diagram.png](../diagrams/sequence_diagram.png)
- Traces Police registration (with atomic storage rollback on chain failure), Forensic custody transfer + analysis, and Court dual-hash verification (`INTACT` / `TAMPERED`).

## 4. Activity Diagram
- Source: [activity_diagram.puml](../diagrams/activity_diagram.puml) · Image: [activity_diagram.png](../diagrams/activity_diagram.png)
- Shows RBAC gate, magic-byte validation, streaming SHA-256, AES-256-GCM encryption, on-chain confirmation/rollback branch, and dual-hash verification branch.

## 5. Deployment Diagram
- Source: [deployment_diagram.puml](../diagrams/deployment_diagram.puml) · Image: [deployment_diagram.png](../diagrams/deployment_diagram.png)
- Maps Client Browser (React + Vite SPA) → **REST API (Flask)** → PostgreSQL/SQLite + Encrypted Off-Chain Storage + 3-peer Permissioned EVM Network (Police, Forensic Lab, Court signers on Hardhat / Hyperledger Besu).
- **PPT Note**: PPT Slide 15 should be updated from `REST API (Node.js)` to `REST API (Flask)`.

## 6. State Chart Diagram
- Source: [state_chart.puml](../diagrams/state_chart.puml) · Image: [state_chart.png](../diagrams/state_chart.png)
- Matches `EvidenceRegistry.EvidenceStatus`: `Collected → Registered → InCustody ⇄ InTransit`, `InCustody ⇄ UnderAnalysis`, `InCustody → Verified → Presented → Archived`, and `→ Tampered` (`Archived` and `Tampered` are terminal).
