// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {AccessControl} from "@openzeppelin/contracts/access/AccessControl.sol";

/**
 * @title EvidenceRegistry
 * @notice Permissioned crime evidence registry and immutable chain-of-custody ledger.
 * @dev Stores only cryptographic SHA-256 hashes, off-chain storage IDs, metadata hashes/URIs,
 *      custodian addresses, and custody transition records. No personal data (PII) or raw files
 *      are stored on-chain. Portable across Hardhat local EVM and Hyperledger Besu.
 */
contract EvidenceRegistry is AccessControl {
    /// @notice Role identifier for Police Officers.
    bytes32 public constant POLICE_ROLE = keccak256("POLICE_ROLE");
    /// @notice Role identifier for Investigation Officers.
    bytes32 public constant INVESTIGATOR_ROLE = keccak256("INVESTIGATOR_ROLE");
    /// @notice Role identifier for Forensic Lab Experts.
    bytes32 public constant FORENSIC_ROLE = keccak256("FORENSIC_ROLE");
    /// @notice Role identifier for Court / Judge accounts.
    bytes32 public constant COURT_ROLE = keccak256("COURT_ROLE");

    /// @notice Lifecycle states matching the system state chart.
    enum EvidenceStatus {
        Collected,
        Registered,
        InCustody,
        InTransit,
        UnderAnalysis,
        Verified,
        Presented,
        Archived,
        Tampered
    }

    /// @notice Core on-chain evidence record (no PII).
    struct Evidence {
        string evidenceId;
        bytes32 sha256Hash;
        string storageId;
        string metadataURI;
        bytes32 metadataHash;
        address currentCustodian;
        address pendingCustodian;
        EvidenceStatus status;
        EvidenceStatus preTransitStatus;
        uint256 createdAt;
        bool exists;
    }

    /// @notice Immutable custody/audit event attached to an evidence item.
    struct CustodyRecord {
        address fromUser;
        address toUser;
        uint256 timestamp;
        string action;
        string note;
    }

    mapping(string => Evidence) private _evidences;
    mapping(string => CustodyRecord[]) private _custodyHistory;
    string[] private _evidenceIds;

    // --- Custom Errors ---
    error EmptyField(string field);
    error DuplicateEvidence(string evidenceId);
    error EvidenceNotFound(string evidenceId);
    error InvalidStatusTransition(EvidenceStatus current, EvidenceStatus expected);
    error NotCurrentCustodian(address caller, address custodian);
    error NotPendingCustodian(address caller, address pending);
    error InvalidRecipient(address recipient);
    error UnauthorizedRole(address caller);
    error TerminalState(string evidenceId, EvidenceStatus status);

    // --- Events ---
    event EvidenceRegistered(
        string indexed evidenceIdIndexed,
        string evidenceId,
        bytes32 sha256Hash,
        string storageId,
        bytes32 metadataHash,
        address indexed custodian,
        uint256 timestamp
    );
    event TransferRequested(
        string indexed evidenceIdIndexed,
        string evidenceId,
        address indexed fromUser,
        address indexed toUser,
        string note,
        uint256 timestamp
    );
    event TransferAccepted(
        string indexed evidenceIdIndexed,
        string evidenceId,
        address indexed fromUser,
        address indexed toUser,
        string note,
        uint256 timestamp
    );
    event TransferRejected(
        string indexed evidenceIdIndexed,
        string evidenceId,
        address indexed rejectedBy,
        address indexed currentCustodian,
        string note,
        uint256 timestamp
    );
    event AnalysisStarted(
        string indexed evidenceIdIndexed,
        string evidenceId,
        address indexed forensicExpert,
        string note,
        uint256 timestamp
    );
    event AnalysisCompleted(
        string indexed evidenceIdIndexed,
        string evidenceId,
        address indexed forensicExpert,
        string note,
        uint256 timestamp
    );
    event EvidenceVerified(
        string indexed evidenceIdIndexed,
        string evidenceId,
        address indexed verifier,
        bytes32 candidateHash,
        bool isIntact,
        EvidenceStatus newStatus,
        uint256 timestamp
    );
    event EvidencePresented(
        string indexed evidenceIdIndexed,
        string evidenceId,
        address indexed courtAccount,
        string note,
        uint256 timestamp
    );
    event EvidenceArchived(
        string indexed evidenceIdIndexed,
        string evidenceId,
        address indexed adminAccount,
        string note,
        uint256 timestamp
    );

    /**
     * @notice Initializes the contract and grants `DEFAULT_ADMIN_ROLE` to `admin`.
     * @param admin Address of the initial system administrator.
     */
    constructor(address admin) {
        if (admin == address(0)) revert InvalidRecipient(admin);
        _grantRole(DEFAULT_ADMIN_ROLE, admin);
    }

    /**
     * @notice Registers a newly collected evidence item and places it in custody of `msg.sender`.
     * @dev Only callable by `POLICE_ROLE` or `INVESTIGATOR_ROLE`. Records Collected -> Registered -> InCustody.
     * @param evidenceId Unique evidence identifier (e.g., EVD-2026-0001).
     * @param sha256Hash SHA-256 digest of the original plaintext file.
     * @param storageId Off-chain encrypted storage identifier (filename or IPFS CID).
     * @param metadataURI URI or reference to off-chain metadata JSON.
     * @param metadataHash SHA-256 digest of the canonical metadata payload.
     * @param note Registration note (must not contain PII).
     */
    function registerEvidence(
        string calldata evidenceId,
        bytes32 sha256Hash,
        string calldata storageId,
        string calldata metadataURI,
        bytes32 metadataHash,
        string calldata note
    ) external {
        if (!hasRole(POLICE_ROLE, msg.sender) && !hasRole(INVESTIGATOR_ROLE, msg.sender)) {
            revert UnauthorizedRole(msg.sender);
        }
        if (bytes(evidenceId).length == 0) revert EmptyField("evidenceId");
        if (sha256Hash == bytes32(0)) revert EmptyField("sha256Hash");
        if (bytes(storageId).length == 0) revert EmptyField("storageId");
        if (_evidences[evidenceId].exists) revert DuplicateEvidence(evidenceId);

        uint256 ts = block.timestamp;
        _evidences[evidenceId] = Evidence({
            evidenceId: evidenceId,
            sha256Hash: sha256Hash,
            storageId: storageId,
            metadataURI: metadataURI,
            metadataHash: metadataHash,
            currentCustodian: msg.sender,
            pendingCustodian: address(0),
            status: EvidenceStatus.InCustody,
            preTransitStatus: EvidenceStatus.InCustody,
            createdAt: ts,
            exists: true
        });
        _evidenceIds.push(evidenceId);

        _custodyHistory[evidenceId].push(
            CustodyRecord({
                fromUser: address(0),
                toUser: msg.sender,
                timestamp: ts,
                action: "COLLECTED_AND_REGISTERED",
                note: note
            })
        );

        emit EvidenceRegistered(
            evidenceId,
            evidenceId,
            sha256Hash,
            storageId,
            metadataHash,
            msg.sender,
            ts
        );
    }

    /**
     * @notice Requests a custody transfer from the current custodian to `toUser`.
     * @param evidenceId Evidence identifier.
     * @param toUser Target custodian address (must hold Police, Investigator, Forensic, or Court role).
     * @param note Transfer reason / note.
     */
    function requestTransfer(
        string calldata evidenceId,
        address toUser,
        string calldata note
    ) external {
        if (
            !hasRole(POLICE_ROLE, msg.sender) &&
            !hasRole(INVESTIGATOR_ROLE, msg.sender) &&
            !hasRole(FORENSIC_ROLE, msg.sender)
        ) {
            revert UnauthorizedRole(msg.sender);
        }
        Evidence storage ev = _getExistingEvidence(evidenceId);
        _ensureNotTerminal(evidenceId, ev.status);

        if (ev.currentCustodian != msg.sender) {
            revert NotCurrentCustodian(msg.sender, ev.currentCustodian);
        }
        if (ev.status != EvidenceStatus.InCustody && ev.status != EvidenceStatus.Verified) {
            revert InvalidStatusTransition(ev.status, EvidenceStatus.InCustody);
        }
        if (toUser == address(0) || toUser == msg.sender || !_isCustodianEligible(toUser)) {
            revert InvalidRecipient(toUser);
        }

        ev.preTransitStatus = ev.status;
        ev.status = EvidenceStatus.InTransit;
        ev.pendingCustodian = toUser;

        uint256 ts = block.timestamp;
        _custodyHistory[evidenceId].push(
            CustodyRecord({
                fromUser: msg.sender,
                toUser: toUser,
                timestamp: ts,
                action: "TRANSFER_REQUESTED",
                note: note
            })
        );

        emit TransferRequested(evidenceId, evidenceId, msg.sender, toUser, note, ts);
    }

    /**
     * @notice Accepts a pending custody transfer. Only callable by `pendingCustodian`.
     * @param evidenceId Evidence identifier.
     * @param note Acceptance note.
     */
    function acceptTransfer(string calldata evidenceId, string calldata note) external {
        if (!_isCustodianEligible(msg.sender)) {
            revert UnauthorizedRole(msg.sender);
        }
        Evidence storage ev = _getExistingEvidence(evidenceId);
        if (ev.status != EvidenceStatus.InTransit) {
            revert InvalidStatusTransition(ev.status, EvidenceStatus.InTransit);
        }
        if (ev.pendingCustodian != msg.sender) {
            revert NotPendingCustodian(msg.sender, ev.pendingCustodian);
        }

        address previousCustodian = ev.currentCustodian;
        ev.currentCustodian = msg.sender;
        ev.pendingCustodian = address(0);
        ev.status = EvidenceStatus.InCustody;

        uint256 ts = block.timestamp;
        _custodyHistory[evidenceId].push(
            CustodyRecord({
                fromUser: previousCustodian,
                toUser: msg.sender,
                timestamp: ts,
                action: "TRANSFER_ACCEPTED",
                note: note
            })
        );

        emit TransferAccepted(evidenceId, evidenceId, previousCustodian, msg.sender, note, ts);
    }

    /**
     * @notice Rejects a pending custody transfer and restores the prior status.
     * @param evidenceId Evidence identifier.
     * @param note Rejection reason.
     */
    function rejectTransfer(string calldata evidenceId, string calldata note) external {
        if (!_isCustodianEligible(msg.sender)) {
            revert UnauthorizedRole(msg.sender);
        }
        Evidence storage ev = _getExistingEvidence(evidenceId);
        if (ev.status != EvidenceStatus.InTransit) {
            revert InvalidStatusTransition(ev.status, EvidenceStatus.InTransit);
        }
        if (ev.pendingCustodian != msg.sender) {
            revert NotPendingCustodian(msg.sender, ev.pendingCustodian);
        }

        ev.pendingCustodian = address(0);
        ev.status = ev.preTransitStatus;

        uint256 ts = block.timestamp;
        _custodyHistory[evidenceId].push(
            CustodyRecord({
                fromUser: msg.sender,
                toUser: ev.currentCustodian,
                timestamp: ts,
                action: "TRANSFER_REJECTED",
                note: note
            })
        );

        emit TransferRejected(evidenceId, evidenceId, msg.sender, ev.currentCustodian, note, ts);
    }

    /**
     * @notice Marks evidence as `UnderAnalysis`. Callable only by the Forensic Expert holding custody.
     * @param evidenceId Evidence identifier.
     * @param note Analysis initiation note.
     */
    function markUnderAnalysis(
        string calldata evidenceId,
        string calldata note
    ) external onlyRole(FORENSIC_ROLE) {
        Evidence storage ev = _getExistingEvidence(evidenceId);
        _ensureNotTerminal(evidenceId, ev.status);
        if (ev.currentCustodian != msg.sender) {
            revert NotCurrentCustodian(msg.sender, ev.currentCustodian);
        }
        if (ev.status != EvidenceStatus.InCustody) {
            revert InvalidStatusTransition(ev.status, EvidenceStatus.InCustody);
        }

        ev.status = EvidenceStatus.UnderAnalysis;
        uint256 ts = block.timestamp;
        _custodyHistory[evidenceId].push(
            CustodyRecord({
                fromUser: msg.sender,
                toUser: msg.sender,
                timestamp: ts,
                action: "ANALYSIS_STARTED",
                note: note
            })
        );

        emit AnalysisStarted(evidenceId, evidenceId, msg.sender, note, ts);
    }

    /**
     * @notice Completes forensic analysis and returns status to `InCustody`.
     * @param evidenceId Evidence identifier.
     * @param note Analysis completion summary / report reference.
     */
    function completeAnalysis(
        string calldata evidenceId,
        string calldata note
    ) external onlyRole(FORENSIC_ROLE) {
        Evidence storage ev = _getExistingEvidence(evidenceId);
        if (ev.currentCustodian != msg.sender) {
            revert NotCurrentCustodian(msg.sender, ev.currentCustodian);
        }
        if (ev.status != EvidenceStatus.UnderAnalysis) {
            revert InvalidStatusTransition(ev.status, EvidenceStatus.UnderAnalysis);
        }

        ev.status = EvidenceStatus.InCustody;
        uint256 ts = block.timestamp;
        _custodyHistory[evidenceId].push(
            CustodyRecord({
                fromUser: msg.sender,
                toUser: msg.sender,
                timestamp: ts,
                action: "ANALYSIS_COMPLETED",
                note: note
            })
        );

        emit AnalysisCompleted(evidenceId, evidenceId, msg.sender, note, ts);
    }

    /**
     * @notice Verifies a candidate SHA-256 hash against the immutable on-chain hash.
     * @dev Only callable by `FORENSIC_ROLE` or `COURT_ROLE`. Updates status to `Verified` on match
     *      or `Tampered` (terminal) on mismatch.
     * @param evidenceId Evidence identifier.
     * @param candidateHash Recomputed SHA-256 digest of the decrypted file.
     * @return intact True if `candidateHash` matches the stored on-chain hash.
     */
    function verifyHash(
        string calldata evidenceId,
        bytes32 candidateHash
    ) external returns (bool intact) {
        if (!hasRole(FORENSIC_ROLE, msg.sender) && !hasRole(COURT_ROLE, msg.sender)) {
            revert UnauthorizedRole(msg.sender);
        }
        if (candidateHash == bytes32(0)) revert EmptyField("candidateHash");

        Evidence storage ev = _getExistingEvidence(evidenceId);
        _ensureNotTerminal(evidenceId, ev.status);

        if (
            ev.status != EvidenceStatus.InCustody &&
            ev.status != EvidenceStatus.Verified &&
            ev.status != EvidenceStatus.Presented
        ) {
            revert InvalidStatusTransition(ev.status, EvidenceStatus.InCustody);
        }

        intact = (ev.sha256Hash == candidateHash);
        if (intact) {
            if (ev.status == EvidenceStatus.InCustody) {
                ev.status = EvidenceStatus.Verified;
            }
        } else {
            ev.status = EvidenceStatus.Tampered;
        }

        uint256 ts = block.timestamp;
        _custodyHistory[evidenceId].push(
            CustodyRecord({
                fromUser: msg.sender,
                toUser: ev.currentCustodian,
                timestamp: ts,
                action: intact ? "VERIFIED_INTACT" : "VERIFIED_TAMPERED",
                note: intact ? "SHA-256 hash matched on-chain record" : "SHA-256 mismatch detected"
            })
        );

        emit EvidenceVerified(
            evidenceId,
            evidenceId,
            msg.sender,
            candidateHash,
            intact,
            ev.status,
            ts
        );
    }

    /**
     * @notice Marks verified evidence as `Presented` in court. Only callable by `COURT_ROLE`.
     * @param evidenceId Evidence identifier.
     * @param note Court presentation reference.
     */
    function markPresented(
        string calldata evidenceId,
        string calldata note
    ) external onlyRole(COURT_ROLE) {
        Evidence storage ev = _getExistingEvidence(evidenceId);
        _ensureNotTerminal(evidenceId, ev.status);
        if (ev.status != EvidenceStatus.Verified) {
            revert InvalidStatusTransition(ev.status, EvidenceStatus.Verified);
        }

        ev.status = EvidenceStatus.Presented;
        uint256 ts = block.timestamp;
        _custodyHistory[evidenceId].push(
            CustodyRecord({
                fromUser: msg.sender,
                toUser: ev.currentCustodian,
                timestamp: ts,
                action: "MARKED_PRESENTED",
                note: note
            })
        );

        emit EvidencePresented(evidenceId, evidenceId, msg.sender, note, ts);
    }

    /**
     * @notice Archives presented evidence (terminal state). Only callable by `DEFAULT_ADMIN_ROLE`.
     * @param evidenceId Evidence identifier.
     * @param note Archival reason / reference.
     */
    function archive(
        string calldata evidenceId,
        string calldata note
    ) external onlyRole(DEFAULT_ADMIN_ROLE) {
        Evidence storage ev = _getExistingEvidence(evidenceId);
        _ensureNotTerminal(evidenceId, ev.status);
        if (ev.status != EvidenceStatus.Presented) {
            revert InvalidStatusTransition(ev.status, EvidenceStatus.Presented);
        }

        ev.status = EvidenceStatus.Archived;
        uint256 ts = block.timestamp;
        _custodyHistory[evidenceId].push(
            CustodyRecord({
                fromUser: msg.sender,
                toUser: ev.currentCustodian,
                timestamp: ts,
                action: "ARCHIVED",
                note: note
            })
        );

        emit EvidenceArchived(evidenceId, evidenceId, msg.sender, note, ts);
    }

    /**
     * @notice Returns full on-chain metadata for an evidence item.
     * @param evidenceId Evidence identifier.
     * @return The `Evidence` struct.
     */
    function getEvidence(string calldata evidenceId) external view returns (Evidence memory) {
        return _getExistingEvidence(evidenceId);
    }

    /**
     * @notice Returns chronological custody history records for an evidence item.
     * @param evidenceId Evidence identifier.
     * @return Array of `CustodyRecord` structs.
     */
    function getCustodyHistory(
        string calldata evidenceId
    ) external view returns (CustodyRecord[] memory) {
        if (!_evidences[evidenceId].exists) revert EvidenceNotFound(evidenceId);
        return _custodyHistory[evidenceId];
    }

    /**
     * @notice Returns total number of registered evidence records.
     * @return Count of evidence items.
     */
    function getEvidenceCount() external view returns (uint256) {
        return _evidenceIds.length;
    }

    /**
     * @notice Returns evidence ID at `index` for reconciliation enumeration.
     * @param index Zero-based index in `_evidenceIds`.
     * @return Evidence identifier string.
     */
    function getEvidenceIdAt(uint256 index) external view returns (string memory) {
        return _evidenceIds[index];
    }

    function _getExistingEvidence(
        string calldata evidenceId
    ) private view returns (Evidence storage) {
        Evidence storage ev = _evidences[evidenceId];
        if (!ev.exists) revert EvidenceNotFound(evidenceId);
        return ev;
    }

    function _ensureNotTerminal(string calldata evidenceId, EvidenceStatus status) private pure {
        if (status == EvidenceStatus.Archived || status == EvidenceStatus.Tampered) {
            revert TerminalState(evidenceId, status);
        }
    }

    function _isCustodianEligible(address account) private view returns (bool) {
        return
            hasRole(POLICE_ROLE, account) ||
            hasRole(INVESTIGATOR_ROLE, account) ||
            hasRole(FORENSIC_ROLE, account) ||
            hasRole(COURT_ROLE, account);
    }
}
