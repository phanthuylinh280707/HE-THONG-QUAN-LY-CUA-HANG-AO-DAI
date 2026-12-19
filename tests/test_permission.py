import pytest

import app as aodai_app
from models import User, db


@pytest.fixture
def client():
    aodai_app.app.config["TESTING"] = True
    aodai_app.app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite://"

    with aodai_app.app.app_context():
        db.drop_all()
        db.create_all()

        for username, full_name, role in (
            ("admin_test", "Admin Test", "admin"),
            ("manager_test", "Manager Test", "manager"),
            ("employee_test", "Employee Test", "employee"),
        ):
            user = User(
                username=username,
                full_name=full_name,
                role=role,
                is_active_account=True,
            )
            user.set_password("12345678")
            db.session.add(user)

        db.session.commit()

        with aodai_app.app.test_client() as test_client:
            yield test_client

        db.session.remove()
        db.drop_all()


def login(client, username):
    return client.post(
        "/api/auth/login",
        json={"username": username, "password": "12345678"},
    )


def test_admin_login(client):
    response = login(client, "admin_test")
    assert response.status_code == 200
    assert response.get_json()["success"] is True


def test_admin_access(client):
    login(client, "admin_test")
    users_res = client.get("/api/admin/users")
    assert users_res.status_code == 200
    dash_res = client.get("/api/dashboard")
    assert dash_res.status_code == 200
    assert dash_res.get_json()["can_view_reports"] is True


def test_employee_cannot_access_admin(client):
    login(client, "employee_test")
    assert client.get("/api/admin/users").status_code == 403
    assert client.get("/api/reports/revenue").status_code == 403
    dash_res = client.get("/api/dashboard")
    assert dash_res.status_code == 200
    assert dash_res.get_json()["can_view_reports"] is False


def test_manager_can_manage_products(client):
    login(client, "manager_test")
    response = client.post(
        "/api/products",
        json={
            "ma_sp": "TEST_MANAGER_01",
            "ten_sp": "Ao dai kiem thu Manager",
            "gia_ban": 1500000,
            "gia_nhap": 900000,
            "so_luong_ton": 10,
            "nguong_toi_thieu": 2,
        },
    )
    assert response.status_code == 201


def test_employee_cannot_manage_products(client):
    login(client, "employee_test")
    response = client.post(
        "/api/products",
        json={
            "ma_sp": "TEST_EMPLOYEE_01",
            "ten_sp": "Ao dai kiem thu Employee",
            "gia_ban": 1500000,
            "gia_nhap": 900000,
            "so_luong_ton": 10,
            "nguong_toi_thieu": 2,
        },
    )
    assert response.status_code == 403


def test_all_roles_can_view_products(client):
    for username in ("admin_test", "manager_test", "employee_test"):
        login(client, username)
        response = client.get("/api/products")
        assert response.status_code == 200


def test_unauthorized_access(client):
    response = client.get("/api/auth/me")
    assert response.status_code == 401


def test_employee_cannot_view_users(client):
    login(client, "employee_test")
    response = client.get("/api/admin/users")
    assert response.status_code == 403
