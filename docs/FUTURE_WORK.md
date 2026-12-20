# Future Work (Out of Scope)

Purpose: Captures capabilities explicitly excluded from the current B.Tech project scope per `PROMPT.md` Section 2.  
Last updated: 2026-12-16  
Related files: [PROMPT.md](../PROMPT.md), [docs/DECISIONS.md](./DECISIONS.md)

---

The following items are intentionally **not** implemented in this project and are reserved for future extensions:

1. **AI/ML Forensic Analysis**: Automated deepfake detection, anomaly scoring, or image/audio forensic classification (current scope restricts "Analyse Evidence" to a custody status transition plus uploading a forensic expert's report).
2. **Legal Admissibility Engine**: Automated judicial admissibility scoring or jurisdiction-specific rules of evidence.
3. **Physical Evidence Hardware Integration**: IoT smart lockers, RFID/NFC physical seal sensors, or barcode/biometric chain-of-custody scanners.
4. **Public Blockchain / Mainnet Deployment**: Deployment to Ethereum mainnet or public testnets (system targets permissioned networks such as Hyperledger Besu / local Hardhat).
5. **Full Case Management Suite**: Suspect profiles, FIR drafting, court docket scheduling, or multi-agency workflow beyond the lightweight `case_ref` string.
6. **Multi-Organization Distributed Validator Cluster**: Deploying separate physical Hyperledger Besu nodes across Police, Forensic Lab, and Court data centers with HSM key custody.
