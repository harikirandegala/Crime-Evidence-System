# Evaluation & Benchmarks

Purpose: Records real measured tamper detection rates, operation latency benchmarks, and role-based access control test matrices.  
Last updated: 2026-12-16  
Related files: [docs/TESTING.md](./TESTING.md), [docs/SECURITY.md](./SECURITY.md), [scripts/tamper_experiment.py](../scripts/tamper_experiment.py), [scripts/benchmark.py](../scripts/benchmark.py), [scripts/access_control_report.py](../scripts/access_control_report.py)

---

## 1. Test Environment

- **Date Measured**: `2026-12-16`
- **Operating System**: `Windows-11-10.0.26300-SP0`
- **Processor**: `AMD64 Family 25 Model 117 Stepping 2, AuthenticAMD` (`16` logical cores)
- **Memory**: `15.23 GB RAM`
- **Runtime Stack**: Python `3.12.10` (`cryptography 49.0.0`, `web3 7.8.0`), Node.js `v24.16.0`, Hardhat local EVM (`chainId 31337`, Solidity `0.8.24`)

## 2. Tamper Detection Experiment

Executed via `python scripts/tamper_experiment.py` against live Flask + `LocalEncryptedStorage` (AES-256-GCM) + Hardhat `EvidenceRegistry.sol` (`5` trials per attack vector, `N = 20` total trials):

| Attack Vector | Trials | Detected | Detection Rate | Ciphertext Mismatches | Plaintext Mismatches |
|---|---:|---:|---:|---:|---:|
| 1-Byte Bit Flip | 5 | 5 | **100.0%** | 5 | 5 |
| Truncation (50%) | 5 | 5 | **100.0%** | 5 | 5 |
| Cross-Evidence File Swap | 5 | 5 | **100.0%** | 5 | 5 |
| Same-Size Candidate Replacement | 5 | 5 | **100.0%** | 5 | 5 |
| **Total** | **20** | **20** | **100.0%** | **20** | **20** |

## 3. Latency Benchmark (1 MB, 10 MB, 100 MB)

Executed via `python scripts/benchmark.py` measuring wall-clock latency across streaming SHA-256 hashing, AES-256-GCM encryption, off-chain storage write, Hardhat on-chain registration + receipt confirmation, and full decrypt + on-chain verification:

| File Size | SHA-256 Hash (ms) | AES-256-GCM Encrypt (ms) | Storage Write (ms) | Chain Write + Confirm (ms) | Decrypt + Verify On-Chain (ms) |
|---:|---:|---:|---:|---:|---:|
| **1 MB** | 0.55 | 3.66 | 4.08 | 24.74 | 34.15 |
| **10 MB** | 5.08 | 3.77 | 9.29 | 16.60 | 39.13 |
| **100 MB** | 56.76 | 57.22 | 84.11 | 15.54 | 237.11 |

![Evidence Pipeline Latency Benchmark](./latency_benchmark.png)

> **Observation**: Cryptographic hashing and AES-256-GCM scale linearly with file size (`~57 ms` each at `100 MB`), while blockchain write latency stays flat (`~15–25 ms` on local Hardhat) because only the fixed-size 32-byte SHA-256 hash and metadata references go on-chain.

## 4. Access-Control Matrix Verification (45 / 45 Cells Passing)

Executed via `python scripts/access_control_report.py` against live Flask RBAC + `EvidenceRegistry.sol`:

| Action | Police | Investigator | Forensic | Court | Admin |
|---|---|---|---|---|---|
| Register Evidence (`POST /evidence`) | ALLOW (Pass) | ALLOW (Pass) | DENY 403 (Pass) | DENY 403 (Pass) | DENY 403 (Pass) |
| Download File (`GET /evidence/{id}/download`) | ALLOW (Pass) | ALLOW (Pass) | ALLOW (Pass) | ALLOW (Pass) | DENY 403 (Pass) |
| Request Transfer (`POST /transfer`) | ALLOW (Pass) | ALLOW (Pass) | ALLOW (Pass) | DENY 403 (Pass) | DENY 403 (Pass) |
| Start Analysis (`POST /analysis/start`) | DENY 403 (Pass) | DENY 403 (Pass) | ALLOW (Pass) | DENY 403 (Pass) | DENY 403 (Pass) |
| Verify Integrity (`POST /verify`) | DENY 403 (Pass) | DENY 403 (Pass) | ALLOW (Pass) | ALLOW (Pass) | DENY 403 (Pass) |
| Mark Presented (`POST /present`) | DENY 403 (Pass) | DENY 403 (Pass) | DENY 403 (Pass) | ALLOW (Pass) | DENY 403 (Pass) |
| Archive Evidence (`POST /archive`) | DENY 403 (Pass) | DENY 403 (Pass) | DENY 403 (Pass) | DENY 403 (Pass) | ALLOW (Pass) |
| View Audit Log (`GET /audit`) | DENY 403 (Pass) | ALLOW (Pass) | DENY 403 (Pass) | DENY 403 (Pass) | ALLOW (Pass) |
| Manage Users (`GET /users`) | DENY 403 (Pass) | DENY 403 (Pass) | DENY 403 (Pass) | DENY 403 (Pass) | ALLOW (Pass) |
