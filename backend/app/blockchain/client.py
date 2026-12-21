"""Web3.py client interfacing with EvidenceRegistry.sol on Hardhat / Hyperledger Besu."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from eth_account import Account
from flask import Flask
from web3 import Web3
from web3.exceptions import ContractLogicError

from app.crypto.hashing import normalize_hex_hash
from app.models import EvidenceStatus, UserRole

ABI_PATH = Path(__file__).resolve().parent / "EvidenceRegistry.abi.json"
DEFAULT_LOCAL_DEPLOYMENT = (
    Path(__file__).resolve().parents[3] / "contracts" / "deployments" / "localhost.json"
)

STATUS_INT_MAP: dict[int, EvidenceStatus] = {
    0: EvidenceStatus.COLLECTED,
    1: EvidenceStatus.REGISTERED,
    2: EvidenceStatus.IN_CUSTODY,
    3: EvidenceStatus.IN_TRANSIT,
    4: EvidenceStatus.UNDER_ANALYSIS,
    5: EvidenceStatus.VERIFIED,
    6: EvidenceStatus.PRESENTED,
    7: EvidenceStatus.ARCHIVED,
    8: EvidenceStatus.TAMPERED,
}


class BlockchainError(Exception):
    """Raised when an EVM RPC call or contract transaction fails."""


@dataclass(frozen=True)
class ChainReceipt:
    """Normalized transaction receipt returned by blockchain writes."""

    tx_hash: str
    block_number: int
    timestamp: datetime
    intact: bool | None = None


@dataclass(frozen=True)
class OnChainEvidence:
    """Normalized on-chain Evidence struct snapshot."""

    evidence_id: str
    sha256_hash: str
    storage_id: str
    metadata_uri: str
    metadata_hash: str
    current_custodian: str
    pending_custodian: str
    status: EvidenceStatus
    created_at: datetime


@dataclass(frozen=True)
class OnChainCustodyRecord:
    """Normalized on-chain CustodyRecord struct."""

    from_user: str
    to_user: str
    timestamp: datetime
    action: str
    note: str


class BlockchainClient:
    """Executes signed transactions and read queries against EvidenceRegistry.sol."""

    def __init__(
        self,
        rpc_url: str,
        chain_id: int,
        contract_address: str,
        role_private_keys: dict[str, str],
        abi_path: Path = ABI_PATH,
    ) -> None:
        self.rpc_url = rpc_url
        self.chain_id = chain_id
        self.contract_address = contract_address
        self.w3 = Web3(Web3.HTTPProvider(rpc_url, request_kwargs={"timeout": 30}))
        self.abi = json.loads(abi_path.read_text(encoding="utf-8"))
        self.signers_by_role: dict[str, Any] = {}
        self.signers_by_address: dict[str, Any] = {}

        for role_name, priv_key in role_private_keys.items():
            if priv_key:
                acct = Account.from_key(priv_key)
                self.signers_by_role[role_name] = acct
                self.signers_by_address[acct.address.lower()] = acct

    @classmethod
    def from_app(cls, app: Flask) -> BlockchainClient:
        """Instantiate BlockchainClient from Flask app configuration."""
        addr = (app.config.get("EVIDENCE_CONTRACT_ADDRESS") or "").strip()
        for candidate in (
            DEFAULT_LOCAL_DEPLOYMENT,
            Path("/app/contracts_deployments/localhost.json"),
        ):
            if not addr and candidate.is_file():
                try:
                    dep = json.loads(candidate.read_text(encoding="utf-8"))
                    addr = str(dep.get("address", "")).strip()
                except Exception:
                    addr = ""

        keys = {
            UserRole.ADMIN.value: app.config.get("ADMIN_PRIVATE_KEY", ""),
            UserRole.POLICE.value: app.config.get("POLICE_PRIVATE_KEY", ""),
            UserRole.FORENSIC.value: app.config.get("FORENSIC_PRIVATE_KEY", ""),
            UserRole.COURT.value: app.config.get("COURT_PRIVATE_KEY", ""),
            UserRole.INVESTIGATOR.value: app.config.get("INVESTIGATOR_PRIVATE_KEY", ""),
        }
        return cls(
            rpc_url=app.config["CHAIN_RPC_URL"],
            chain_id=int(app.config["CHAIN_ID"]),
            contract_address=addr,
            role_private_keys=keys,
        )

    def _get_contract(self):
        if not self.contract_address:
            raise BlockchainError("EVIDENCE_CONTRACT_ADDRESS is not configured.")
        checksum = Web3.to_checksum_address(self.contract_address)
        return self.w3.eth.contract(address=checksum, abi=self.abi)

    def _resolve_signer(self, role: UserRole, wallet_address: str | None = None):
        if wallet_address and wallet_address.lower() in self.signers_by_address:
            return self.signers_by_address[wallet_address.lower()]
        acct = self.signers_by_role.get(role.value)
        if acct is None:
            raise BlockchainError(f"No signer private key configured for role '{role.value}'.")
        return acct

    def resolve_address(self, role: UserRole, wallet_address: str | None = None) -> str:
        """Return checksum EVM address associated with user or role."""
        if wallet_address:
            return Web3.to_checksum_address(wallet_address)
        return self._resolve_signer(role).address

    def _send_tx(self, fn_call, signer) -> tuple[Any, datetime]:
        try:
            nonce = self.w3.eth.get_transaction_count(signer.address, "pending")
            tx = fn_call.build_transaction(
                {
                    "from": signer.address,
                    "nonce": nonce,
                    "chainId": self.chain_id,
                    "gas": 1_500_000,
                    "gasPrice": self.w3.eth.gas_price,
                }
            )
            signed = signer.sign_transaction(tx)
            tx_hash = self.w3.eth.send_raw_transaction(signed.raw_transaction)
            receipt = self.w3.eth.wait_for_transaction_receipt(tx_hash, timeout=30)
            if receipt["status"] != 1:
                raise BlockchainError(f"Transaction {tx_hash.hex()} reverted on-chain.")
            block = self.w3.eth.get_block(receipt["blockNumber"])
            ts = datetime.fromtimestamp(int(block["timestamp"]), tz=UTC)
            return receipt, ts
        except ContractLogicError as exc:
            raise BlockchainError(f"Smart contract reverted: {exc}") from exc
        except BlockchainError:
            raise
        except Exception as exc:
            raise BlockchainError(f"Blockchain transaction failed: {exc}") from exc

    def register_evidence(
        self,
        *,
        actor_role: UserRole,
        actor_wallet: str | None,
        evidence_id: str,
        plaintext_sha256: str,
        storage_id: str,
        metadata_uri: str,
        metadata_hash: str,
        note: str,
    ) -> ChainReceipt:
        contract = self._get_contract()
        signer = self._resolve_signer(actor_role, actor_wallet)
        receipt, ts = self._send_tx(
            contract.functions.registerEvidence(
                evidence_id,
                normalize_hex_hash(plaintext_sha256),
                storage_id,
                metadata_uri,
                normalize_hex_hash(metadata_hash),
                note,
            ),
            signer,
        )
        return ChainReceipt(
            tx_hash="0x" + receipt["transactionHash"].hex().removeprefix("0x"),
            block_number=int(receipt["blockNumber"]),
            timestamp=ts,
        )

    def request_transfer(
        self,
        *,
        actor_role: UserRole,
        actor_wallet: str | None,
        evidence_id: str,
        to_address: str,
        note: str,
    ) -> ChainReceipt:
        contract = self._get_contract()
        signer = self._resolve_signer(actor_role, actor_wallet)
        receipt, ts = self._send_tx(
            contract.functions.requestTransfer(
                evidence_id, Web3.to_checksum_address(to_address), note
            ),
            signer,
        )
        return ChainReceipt(
            tx_hash="0x" + receipt["transactionHash"].hex().removeprefix("0x"),
            block_number=int(receipt["blockNumber"]),
            timestamp=ts,
        )

    def accept_transfer(
        self,
        *,
        actor_role: UserRole,
        actor_wallet: str | None,
        evidence_id: str,
        note: str,
    ) -> ChainReceipt:
        contract = self._get_contract()
        signer = self._resolve_signer(actor_role, actor_wallet)
        receipt, ts = self._send_tx(
            contract.functions.acceptTransfer(evidence_id, note),
            signer,
        )
        return ChainReceipt(
            tx_hash="0x" + receipt["transactionHash"].hex().removeprefix("0x"),
            block_number=int(receipt["blockNumber"]),
            timestamp=ts,
        )

    def reject_transfer(
        self,
        *,
        actor_role: UserRole,
        actor_wallet: str | None,
        evidence_id: str,
        note: str,
    ) -> ChainReceipt:
        contract = self._get_contract()
        signer = self._resolve_signer(actor_role, actor_wallet)
        receipt, ts = self._send_tx(
            contract.functions.rejectTransfer(evidence_id, note),
            signer,
        )
        return ChainReceipt(
            tx_hash="0x" + receipt["transactionHash"].hex().removeprefix("0x"),
            block_number=int(receipt["blockNumber"]),
            timestamp=ts,
        )

    def mark_under_analysis(
        self,
        *,
        actor_role: UserRole,
        actor_wallet: str | None,
        evidence_id: str,
        note: str,
    ) -> ChainReceipt:
        contract = self._get_contract()
        signer = self._resolve_signer(actor_role, actor_wallet)
        receipt, ts = self._send_tx(
            contract.functions.markUnderAnalysis(evidence_id, note),
            signer,
        )
        return ChainReceipt(
            tx_hash="0x" + receipt["transactionHash"].hex().removeprefix("0x"),
            block_number=int(receipt["blockNumber"]),
            timestamp=ts,
        )

    def complete_analysis(
        self,
        *,
        actor_role: UserRole,
        actor_wallet: str | None,
        evidence_id: str,
        note: str,
    ) -> ChainReceipt:
        contract = self._get_contract()
        signer = self._resolve_signer(actor_role, actor_wallet)
        receipt, ts = self._send_tx(
            contract.functions.completeAnalysis(evidence_id, note),
            signer,
        )
        return ChainReceipt(
            tx_hash="0x" + receipt["transactionHash"].hex().removeprefix("0x"),
            block_number=int(receipt["blockNumber"]),
            timestamp=ts,
        )

    def verify_hash(
        self,
        *,
        actor_role: UserRole,
        actor_wallet: str | None,
        evidence_id: str,
        candidate_sha256: str,
    ) -> ChainReceipt:
        contract = self._get_contract()
        signer = self._resolve_signer(actor_role, actor_wallet)
        candidate_bytes = normalize_hex_hash(candidate_sha256)
        receipt, ts = self._send_tx(
            contract.functions.verifyHash(evidence_id, candidate_bytes),
            signer,
        )
        ev_logs = contract.events.EvidenceVerified().process_receipt(receipt)
        intact = bool(ev_logs[0]["args"]["isIntact"]) if ev_logs else None
        return ChainReceipt(
            tx_hash="0x" + receipt["transactionHash"].hex().removeprefix("0x"),
            block_number=int(receipt["blockNumber"]),
            timestamp=ts,
            intact=intact,
        )

    def mark_presented(
        self,
        *,
        actor_role: UserRole,
        actor_wallet: str | None,
        evidence_id: str,
        note: str,
    ) -> ChainReceipt:
        contract = self._get_contract()
        signer = self._resolve_signer(actor_role, actor_wallet)
        receipt, ts = self._send_tx(
            contract.functions.markPresented(evidence_id, note),
            signer,
        )
        return ChainReceipt(
            tx_hash="0x" + receipt["transactionHash"].hex().removeprefix("0x"),
            block_number=int(receipt["blockNumber"]),
            timestamp=ts,
        )

    def archive(
        self,
        *,
        actor_role: UserRole,
        actor_wallet: str | None,
        evidence_id: str,
        note: str,
    ) -> ChainReceipt:
        contract = self._get_contract()
        signer = self._resolve_signer(actor_role, actor_wallet)
        receipt, ts = self._send_tx(
            contract.functions.archive(evidence_id, note),
            signer,
        )
        return ChainReceipt(
            tx_hash="0x" + receipt["transactionHash"].hex().removeprefix("0x"),
            block_number=int(receipt["blockNumber"]),
            timestamp=ts,
        )

    def get_evidence(self, evidence_id: str) -> OnChainEvidence:
        contract = self._get_contract()
        try:
            raw = contract.functions.getEvidence(evidence_id).call()
        except Exception as exc:
            raise BlockchainError(
                f"Failed to read evidence '{evidence_id}' from chain: {exc}"
            ) from exc
        return OnChainEvidence(
            evidence_id=raw[0],
            sha256_hash=raw[1].hex().removeprefix("0x"),
            storage_id=raw[2],
            metadata_uri=raw[3],
            metadata_hash=raw[4].hex().removeprefix("0x"),
            current_custodian=raw[5],
            pending_custodian=raw[6],
            status=STATUS_INT_MAP[int(raw[7])],
            created_at=datetime.fromtimestamp(int(raw[9]), tz=UTC),
        )

    def get_custody_history(self, evidence_id: str) -> list[OnChainCustodyRecord]:
        contract = self._get_contract()
        try:
            rows = contract.functions.getCustodyHistory(evidence_id).call()
        except Exception as exc:
            raise BlockchainError(
                f"Failed to read custody history for '{evidence_id}': {exc}"
            ) from exc
        return [
            OnChainCustodyRecord(
                from_user=r[0],
                to_user=r[1],
                timestamp=datetime.fromtimestamp(int(r[2]), tz=UTC),
                action=r[3],
                note=r[4],
            )
            for r in rows
        ]

    def get_evidence_count(self) -> int:
        contract = self._get_contract()
        return int(contract.functions.getEvidenceCount().call())

    def get_evidence_id_at(self, index: int) -> str:
        contract = self._get_contract()
        return str(contract.functions.getEvidenceIdAt(index).call())

    def health_check(self) -> tuple[bool, dict[str, Any]]:
        try:
            if not self.w3.is_connected():
                return False, {"connected": False, "message": "RPC node unreachable"}
            block = int(self.w3.eth.block_number)
            chain_id = int(self.w3.eth.chain_id)
            deployed = False
            if self.contract_address:
                code = self.w3.eth.get_code(Web3.to_checksum_address(self.contract_address))
                deployed = len(code) > 0
            return deployed, {
                "connected": True,
                "chain_id": chain_id,
                "block_number": block,
                "contract_address": self.contract_address or None,
                "contract_deployed": deployed,
            }
        except Exception as exc:
            return False, {"connected": False, "message": str(exc)}
