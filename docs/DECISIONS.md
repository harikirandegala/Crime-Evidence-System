# Architecture Decision Records (ADR)

Purpose: Records key technology choices, trade-offs, and any deviations or resolutions relative to the PPT/abstract.  
Last updated: 2026-12-16  
Related files: [PROMPT.md](../PROMPT.md), [docs/ARCHITECTURE.md](./ARCHITECTURE.md), [docs/FUTURE_WORK.md](./FUTURE_WORK.md)

---

## ADR-001: Backend Framework — Python Flask over Node.js

- **Context**: The project abstract specifies Flask/Django, whereas PPT Slide 15 (Deployment Diagram) labels the application server `REST API (Node.js)`.
- **Decision**: Use **Python Flask** (Blueprints, Flask-JWT-Extended, Marshmallow/Pydantic, SQLAlchemy, Alembic, `web3.py`, `cryptography`).
- **Alternatives Considered**: Express/NestJS (Node.js), Django.
- **Consequences**: Aligns with the abstract and simplifies streaming SHA-256 + AES-256-GCM + PDF/CSV reporting in Python. **Action required for PPT**: Update Slide 15 label from `REST API (Node.js)` to `REST API (Flask)`.

## ADR-002: Permissioned Blockchain — Hardhat Local EVM (Portable to Hyperledger Besu)

- **Context**: The system requires smart-contract custody tracking and three peer/validator identities (Police, Forensic Lab, Court) runnable smoothly on a 16 GB Windows laptop.
- **Decision**: Implement contracts in **Solidity 0.8.x + OpenZeppelin AccessControl** running on a **Hardhat local EVM node** (`chainId 31337`), using three distinct signer accounts for Police, Forensic Lab, and Court (plus Admin and Investigator). Design remains standard EVM and directly portable to Hyperledger Besu IBFT 2.0/QBFT.
- **Alternatives Considered**: Hyperledger Fabric (too heavy for local single-laptop demo), Ganache (deprecated), public testnets (explicitly out of scope).
- **Consequences**: Fast, deterministic local tests and live demo; single-node consensus is explicitly documented as a local simulation limitation compared to multi-host Besu validators.

## ADR-003: Off-Chain Storage Abstraction (`StorageProvider`)

- **Context**: The PPT architecture references IPFS, while local reliability and encrypted file control are required for an offline/laptop demo.
- **Decision**: Define a `StorageProvider` interface with **`LocalEncryptedStorage`** as the default adapter and **`IPFSStorage`** (Kubo HTTP API) as an optional adapter. All bytes are encrypted with AES-256-GCM *before* leaving the backend to either adapter.
- **Alternatives Considered**: Hardcoding local filesystem only, or requiring an external IPFS daemon at all times.
- **Consequences**: Zero external daemon friction during viva demos while preserving architectural fidelity to IPFS.

## ADR-004: Dual-Hash Integrity Verification

- **Context**: Off-chain encrypted storage could fail either due to disk/storage corruption or deliberate plaintext tampering/file replacement.
- **Decision**: Anchor the **plaintext SHA-256** on-chain (`EvidenceRegistry.sol`) and store both **plaintext SHA-256** and **ciphertext SHA-256** in PostgreSQL/SQLite. Verification checks ciphertext hash first, then decrypts and checks plaintext hash against the on-chain hash.
- **Alternatives Considered**: Storing only plaintext hash.
- **Consequences**: Clearly distinguishes storage corruption from content tampering during verification and Tamper Demo.
