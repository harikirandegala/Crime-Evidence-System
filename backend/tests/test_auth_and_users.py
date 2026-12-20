"""Integration tests for JWT auth, lockout, refresh rotation, logout, and RBAC user admin."""

from __future__ import annotations

from flask.testing import FlaskClient

from tests.conftest import login_as


def test_login_lockout_and_admin_unlock(client: FlaskClient):
    # Fail 3 times (MAX_FAILED_LOGINS = 3 in test config)
    for _ in range(3):
        resp = client.post(
            "/api/v1/auth/login",
            json={"username": "police1", "password": "WrongPassword!"},
        )
        assert resp.status_code == 401

    # 4th attempt even with right password returns 423 Locked
    locked = client.post(
        "/api/v1/auth/login",
        json={"username": "police1", "password": "PolicePass123!"},
    )
    assert locked.status_code == 423
    assert locked.get_json()["error"]["code"] == "ACCOUNT_LOCKED"

    # Admin unlocks police1
    admin_hdr = login_as(client, "admin", "AdminPass123!")
    users_resp = client.get("/api/v1/users", headers=admin_hdr)
    police_id = next(u["id"] for u in users_resp.get_json()["users"] if u["username"] == "police1")

    unlock = client.patch(
        f"/api/v1/users/{police_id}/status",
        headers=admin_hdr,
        json={"is_active": True, "unlock_account": True},
    )
    assert unlock.status_code == 200

    # Login now succeeds
    ok = client.post(
        "/api/v1/auth/login",
        json={"username": "police1", "password": "PolicePass123!"},
    )
    assert ok.status_code == 200
    assert ok.get_json()["user"]["role"] == "police"


def test_refresh_rotation_reuse_detection_and_logout(client: FlaskClient):
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"username": "forensic1", "password": "ForensicPass123!"},
    )
    data = login_resp.get_json()
    access1 = data["access_token"]
    refresh1 = data["refresh_token"]

    # Refresh rotates token
    ref_resp = client.post(
        "/api/v1/auth/refresh",
        headers={"Authorization": f"Bearer {refresh1}"},
    )
    assert ref_resp.status_code == 200
    access2 = ref_resp.get_json()["access_token"]
    refresh2 = ref_resp.get_json()["refresh_token"]
    assert refresh2 != refresh1

    # Reusing refresh1 fails and revokes refresh2 as well
    reuse = client.post(
        "/api/v1/auth/refresh",
        headers={"Authorization": f"Bearer {refresh1}"},
    )
    assert reuse.status_code == 401

    after_reuse = client.post(
        "/api/v1/auth/refresh",
        headers={"Authorization": f"Bearer {refresh2}"},
    )
    assert after_reuse.status_code == 401

    # Logout revokes access token
    out = client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {access2}"},
        json={},
    )
    assert out.status_code == 200

    me_after = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access2}"})
    assert me_after.status_code == 401
    assert access1 != access2


def test_users_rbac_matrix_and_admin_lifecycle(client: FlaskClient):
    # Non-admin roles cannot access admin user endpoints
    for uname, pwd in [
        ("police1", "PolicePass123!"),
        ("investigator1", "InvestPass123!"),
        ("forensic1", "ForensicPass123!"),
        ("court1", "CourtPass123!"),
    ]:
        hdr = login_as(client, uname, pwd)
        assert client.get("/api/v1/users", headers=hdr).status_code == 403
        assert (
            client.post(
                "/api/v1/users",
                headers=hdr,
                json={
                    "username": "x",
                    "email": "x@x.com",
                    "full_name": "X",
                    "role": "police",
                    "password": "Password123!",
                },
            ).status_code
            == 403
        )
        # Custodians directory is allowed for authenticated users
        cust = client.get("/api/v1/users/custodians", headers=hdr)
        assert cust.status_code == 200
        assert len(cust.get_json()["custodians"]) >= 3

    # Admin creates a new officer, updates role, deactivates
    admin_hdr = login_as(client, "admin", "AdminPass123!")
    created = client.post(
        "/api/v1/users",
        headers=admin_hdr,
        json={
            "username": "police2",
            "email": "police2@evidence.local",
            "full_name": "Demo Officer 2",
            "badge_or_dept_id": "POL-102",
            "role": "police",
            "password": "StrongPassword99!",
        },
    )
    assert created.status_code == 201
    uid = created.get_json()["user"]["id"]

    patched_role = client.patch(
        f"/api/v1/users/{uid}/role",
        headers=admin_hdr,
        json={"role": "investigator"},
    )
    assert patched_role.status_code == 200
    assert patched_role.get_json()["user"]["role"] == "investigator"

    deactivated = client.patch(
        f"/api/v1/users/{uid}/status",
        headers=admin_hdr,
        json={"is_active": False},
    )
    assert deactivated.status_code == 200
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"username": "police2", "password": "StrongPassword99!"},
        ).status_code
        == 403
    )
