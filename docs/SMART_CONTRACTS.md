# Smart Contracts Specification (`EvidenceRegistry.sol`)

Purpose: Documents the Solidity contract architecture, roles, state machine, structs, functions, events, and custom errors.  
Last updated: 2026-12-16  
Related files: [docs/ARCHITECTURE.md](./ARCHITECTURE.md), [docs/UML.md](./UML.md), [docs/TESTING.md](./TESTING.md), [contracts/contracts/EvidenceRegistry.sol](../contracts/contracts/EvidenceRegistry.sol)

---

## 1. Contract Overview

- **Contract**: `EvidenceRegistry.sol` (Solidity `^0.8.24`, OpenZeppelin `AccessControl` v5.2.0)
- **Network**: Hardhat local EVM (`chainId: 31337`), portable to Hyperledger Besu
- **Deployment script**: [contracts/scripts/deploy.js](../contracts/scripts/deploy.js)

## 2. State Machine (`EvidenceStatus`)

```
Collected (0) → Registered (1) → InCustody (2) ⇄ InTransit (3)
                                      ↕
                                UnderAnalysis (4)
                                      ↓
                                 Verified (5) → Presented (6) → Archived (7) [terminal]
                                      ↓
                                 Tampered (8) [terminal]
```

- `registerEvidence` records collection + registration and places evidence into `InCustody` of the registering officer.
- `InCustody ⇄ InTransit` via `requestTransfer` / `acceptTransfer` / `rejectTransfer` (`Verified` may also enter `InTransit`; rejecting restores prior status, accepting sets `InCustody`).
- `InCustody ⇄ UnderAnalysis` via `markUnderAnalysis` / `completeAnalysis`.
- `InCustody | Verified | Presented → Verified | Tampered` via `verifyHash` (if intact: `InCustody → Verified`, else preserves `Verified`/`Presented`; if mismatch: `→ Tampered`).
- `Verified → Presented` via `markPresented` (`COURT_ROLE`).
- `Presented → Archived` via `archive` (`DEFAULT_ADMIN_ROLE`).
- `Archived` and `Tampered` are terminal states (`TerminalState` error on any mutation).

## 3. Roles (`AccessControl`)

| Constant | Role | Permitted Contract Functions |
|---|---|---|
| `DEFAULT_ADMIN_ROLE` | Admin | `grantRole`, `revokeRole`, `renounceRole`, `archive` |
| `POLICE_ROLE` | Police Officer | `registerEvidence`, `requestTransfer`, `acceptTransfer`, `rejectTransfer` |
| `INVESTIGATOR_ROLE` | Investigation Officer | `registerEvidence`, `requestTransfer`, `acceptTransfer`, `rejectTransfer` |
| `FORENSIC_ROLE` | Forensic Expert (Lab) | `requestTransfer`, `acceptTransfer`, `rejectTransfer`, `markUnderAnalysis`, `completeAnalysis`, `verifyHash` |
| `COURT_ROLE` | Court / Judge | `acceptTransfer`, `rejectTransfer`, `verifyHash`, `markPresented` |

No role can edit or delete registered `sha256Hash`, `storageId`, `metadataHash`, `metadataURI`, or `createdAt`. No PII is stored on-chain.

## 4. Data Structures

- **`Evidence`**: `evidenceId (string)`, `sha256Hash (bytes32)`, `storageId (string)`, `metadataURI (string)`, `metadataHash (bytes32)`, `currentCustodian (address)`, `pendingCustodian (address)`, `status (EvidenceStatus)`, `preTransitStatus (EvidenceStatus)`, `createdAt (uint256)`, `exists (bool)`.
- **`CustodyRecord`**: `fromUser (address)`, `toUser (address)`, `timestamp (uint256)`, `action (string)`, `note (string)`.

## 5. Functions

### State-Changing Functions
- `registerEvidence(evidenceId, sha256Hash, storageId, metadataURI, metadataHash, note)`
- `requestTransfer(evidenceId, toUser, note)`
- `acceptTransfer(evidenceId, note)`
- `rejectTransfer(evidenceId, note)`
- `markUnderAnalysis(evidenceId, note)`
- `completeAnalysis(evidenceId, note)`
- `verifyHash(evidenceId, candidateHash) returns (bool intact)`
- `markPresented(evidenceId, note)`
- `archive(evidenceId, note)`

### Read-Only View Functions
- `getEvidence(evidenceId) returns (Evidence)`
- `getCustodyHistory(evidenceId) returns (CustodyRecord[])`
- `getEvidenceCount() returns (uint256)`
- `getEvidenceIdAt(index) returns (string)`

## 6. Events & Custom Errors

- **Events**: `EvidenceRegistered`, `TransferRequested`, `TransferAccepted`, `TransferRejected`, `AnalysisStarted`, `AnalysisCompleted`, `EvidenceVerified`, `EvidencePresented`, `EvidenceArchived`.
- **Custom Errors**: `EmptyField`, `DuplicateEvidence`, `EvidenceNotFound`, `InvalidStatusTransition`, `NotCurrentCustodian`, `NotPendingCustodian`, `InvalidRecipient`, `UnauthorizedRole`, `TerminalState`.
