"""Seed demo users (all 5 roles) and 5 sample evidence items across lifecycle statuses."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
IMPORT_ROOT = BACKEND_DIR if BACKEND_DIR.is_dir() else ROOT_DIR
if str(IMPORT_ROOT) not in sys.path:
    sys.path.insert(0, str(IMPORT_ROOT))

from app import create_app  # noqa: E402
from app.seed_data import seed_demo_data  # noqa: E402


def seed_database(skip_evidence: bool = False) -> None:
    app = create_app()
    try:
        print(seed_demo_data(app, skip_evidence=skip_evidence))
    except RuntimeError as exc:
        raise SystemExit(str(exc)) from exc


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed demo users and sample evidence.")
    parser.add_argument("--users-only", action="store_true", help="Seed only demo user accounts.")
    args = parser.parse_args()
    seed_database(skip_evidence=args.users_only)
