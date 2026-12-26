import pytest

import app as aodai_app
from models import User, db


@pytest.fixture
def client():
    aodai_app.app.config["TESTING"] = True
    aodai_app.app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite://"
    aodai_app._reset_login_fail_tracker()

    with aodai_app.app.app_context():
        db.drop_all()
        db.create_all()

        admin = User(username="admin_auth", full_name="Admin Auth", role="admin", is_active_account=True)
        admin.set_password("Admin@123")
        locked = User(username="locked_user", full_name="Locked User", role="employee", is_active_account=False)
        locked.set_password("Locked@123")
        db.session.add_all([admin, locked])
        db.session.commit()

        with aodai_app.app.test_client() as test_client:
            yield test_client

        db.session.remove()
        db.drop_all()
        aodai_app._reset_login_fail_tracker()


def test_login_case_insensitive_and_logout_clears_session(client):
    res = client.post("/api/auth/login", json={"username": "  ADMIN_AUTH ", "password": "Admin@123"})
    assert res.status_code == 200
    body = res.get_json()
    assert body["success"] is True
    assert body["user"]["username"] == "admin_auth"

    me_before = client.get("/api/auth/me")
    assert me_before.status_code == 200

    logout_res = client.post("/api/auth/logout")
    assert logout_res.status_code == 200
    logout_data = logout_res.get_json()
    assert logout_data["success"] is True
    assert logout_data["username"] == "admin_auth"
    assert logout_data["logged_out_at"]

    me_after = client.get("/api/auth/me")
    assert me_after.status_code == 401


def test_login_rejects_empty_and_overlong_credentials(client):
    empty_res = client.post("/api/auth/login", json={"username": "", "password": ""})
    assert empty_res.status_code == 400

    long_res = client.post("/api/auth/login", json={"username": "a" * 60, "password": "Admin@123"})
    assert long_res.status_code == 400


def test_login_temporary_lock_after_five_failures_and_disabled_account(client):
    for _ in range(4):
        bad = client.post("/api/auth/login", json={"username": "admin_auth", "password": "WrongPassword"})
        assert bad.status_code == 401

    fifth = client.post("/api/auth/login", json={"username": "admin_auth", "password": "WrongPassword"})
    assert fifth.status_code == 429
    assert fifth.get_json()["retry_after"] > 0

    blocked = client.post("/api/auth/login", json={"username": "admin_auth", "password": "Admin@123"})
    assert blocked.status_code == 429

    disabled = client.post("/api/auth/login", json={"username": "locked_user", "password": "Locked@123"})
    assert disabled.status_code == 403
