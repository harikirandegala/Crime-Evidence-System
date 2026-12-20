"""Shared pytest fixtures for backend unit and integration tests."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

import pytest
from flask import Flask
from flask.testing import FlaskClient

from app import create_app
from app.extensions import session_scope
from app.models import User, UserRole
from app.security.passwords import hash_password

TEST_AES_KEY = "a" * 64


@pytest.fixture()
def app(tmp_path: Path) -> Generator[Flask, None, None]:
    """Create a fresh isolated Flask app with in-memory SQLite and temp storage."""
    storage_dir = tmp_path / "storage"
    storage_dir.mkdir(parents=True, exist_ok=True)
    flask_app = create_app(
        "testing",
        overrides={
            "SECRET_KEY": "test-secret-key-32-bytes-minimum-xx",
            "JWT_SECRET_KEY": "test-jwt-secret-key-32-bytes-min-xx",
            "AES_MASTER_KEY": TEST_AES_KEY,
            "LOCAL_STORAGE_PATH": str(storage_dir),
            "MAX_FAILED_LOGINS": 3,
            "LOCKOUT_MINUTES": 15,
        },
    )

    with session_scope(flask_app) as db:
        users = [
            User(
                username="admin",
                email="admin@evidence.local",
                full_name="System Admin",
                badge_or_dept_id="ADM-001",
                role=UserRole.ADMIN,
                wallet_address="0xf39Fd6e51aad88F6F4ce6aB8827279cffFb92266",
                password_hash=hash_password("AdminPass123!"),
            ),
            User(
                username="police1",
                email="police1@evidence.local",
                full_name="Demo Police Officer",
                badge_or_dept_id="POL-101",
                role=UserRole.POLICE,
                wallet_address="0x70997970C51812dc3A010C7d01b50e0d17dc79C8",
                password_hash=hash_password("PolicePass123!"),
            ),
            User(
                username="investigator1",
                email="inv1@evidence.local",
                full_name="Demo Investigation Officer",
                badge_or_dept_id="INV-201",
                role=UserRole.INVESTIGATOR,
                wallet_address="0x15d34AAf54267DB7D7c367839AAf71A00a2C6A65",
                password_hash=hash_password("InvestPass123!"),
            ),
            User(
                username="forensic1",
                email="forensic1@evidence.local",
                full_name="Demo Forensic Expert",
                badge_or_dept_id="LAB-301",
                role=UserRole.FORENSIC,
                wallet_address="0x3C44CdDdB6a900fa2b585dd299e03d12FA4293BC",
                password_hash=hash_password("ForensicPass123!"),
            ),
            User(
                username="court1",
                email="court1@evidence.local",
                full_name="Demo Court Judge",
                badge_or_dept_id="CRT-401",
                role=UserRole.COURT,
                wallet_address="0x90F79bf6EB2c4f870365E785982E1f101E93b906",
                password_hash=hash_password("CourtPass123!"),
            ),
        ]
        db.add_all(users)

    yield flask_app
    flask_app.extensions["db_engine"].dispose()


@pytest.fixture()
def client(app: Flask) -> FlaskClient:
    """Return Flask test client."""
    return app.test_client()


def login_as(client: FlaskClient, username: str, password: str) -> dict[str, str]:
    """Authenticate and return Authorization header dict."""
    resp = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert resp.status_code == 200, resp.get_json()
    token = resp.get_json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
