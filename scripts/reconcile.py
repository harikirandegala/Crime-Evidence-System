"""Reconcile PostgreSQL/SQLite cache against the authoritative EvidenceRegistry.sol ledger."""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
IMPORT_ROOT = BACKEND_DIR if BACKEND_DIR.is_dir() else ROOT_DIR
if str(IMPORT_ROOT) not in sys.path:
    sys.path.insert(0, str(IMPORT_ROOT))

from sqlalchemy import select  # noqa: E402

from app import create_app  # noqa: E402
from app.blockchain.client import BlockchainClient  # noqa: E402
from app.extensions import session_scope  # noqa: E402
from app.models import CustodyEvent, Evidence  # noqa: E402


@dataclass
class DriftReport:
    """Summary of discrepancies between database cache and on-chain source of truth."""

    chain_count: int
    db_count: int
    missing_in_db: list[str] = field(default_factory=list)
    missing_on_chain: list[str] = field(default_factory=list)
    field_mismatches: list[dict[str, object]] = field(default_factory=list)

    @property
    def is_clean(self) -> bool:
        return not (self.missing_in_db or self.missing_on_chain or self.field_mismatches)


def reconcile_db_and_chain(db, chain: BlockchainClient) -> DriftReport:
    """Compare all on-chain evidence items and custody counts with DB rows."""
    chain_count = chain.get_evidence_count()
    chain_ids = [chain.get_evidence_id_at(i) for i in range(chain_count)]
    db_rows = {ev.evidence_id: ev for ev in db.scalars(select(Evidence)).all()}

    missing_in_db = [eid for eid in chain_ids if eid not in db_rows]
    chain_id_set = set(chain_ids)
    missing_on_chain = [eid for eid in db_rows if eid not in chain_id_set]

    mismatches: list[dict[str, object]] = []
    for eid in chain_ids:
        if eid not in db_rows:
            continue
        db_ev = db_rows[eid]
        onchain = chain.get_evidence(eid)
        chain_history = chain.get_custody_history(eid)
        db_history_count = len(
            db.scalars(select(CustodyEvent.id).where(CustodyEvent.evidence_id == eid)).all()
        )

        diffs: list[str] = []
        if db_ev.plaintext_sha256.lower() != onchain.sha256_hash.lower():
            diffs.append(
                f"sha256 mismatch (db={db_ev.plaintext_sha256}, chain={onchain.sha256_hash})"
            )
        if db_ev.status != onchain.status:
            diffs.append(f"status mismatch (db={db_ev.status.value}, chain={onchain.status.value})")
        if db_ev.storage_id != onchain.storage_id:
            diffs.append(f"storage_id mismatch (db={db_ev.storage_id}, chain={onchain.storage_id})")
        if db_history_count != len(chain_history):
            diffs.append(
                f"custody event count mismatch (db={db_history_count}, chain={len(chain_history)})"
            )

        if diffs:
            mismatches.append({"evidence_id": eid, "diffs": diffs})

    return DriftReport(
        chain_count=chain_count,
        db_count=len(db_rows),
        missing_in_db=missing_in_db,
        missing_on_chain=missing_on_chain,
        field_mismatches=mismatches,
    )


def main() -> int:
    app = create_app()
    chain: BlockchainClient = app.extensions["blockchain_client"]
    with session_scope(app) as db:
        report = reconcile_db_and_chain(db, chain)

    print(f"Reconciliation Summary: chain={report.chain_count}, db={report.db_count}")
    if report.missing_in_db:
        print("Missing in DB:", report.missing_in_db)
    if report.missing_on_chain:
        print("Missing on-chain:", report.missing_on_chain)
    if report.field_mismatches:
        print("Field mismatches:")
        for item in report.field_mismatches:
            print(f"  - {item['evidence_id']}: {', '.join(item['diffs'])}")
    if report.is_clean:
        print("STATUS: CLEAN (zero drift between DB and blockchain).")
        return 0
    print("STATUS: DRIFT DETECTED.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
