
import pytest

from app import app, db, User


# Tao moi co so du lieu de kiem thu
@pytest.fixture
def client():

    app.config["TESTING"] = True
    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite://"

    with app.app_context():

        db.drop_all()
        db.create_all()

        # Tao tai khoan Admin
        admin = User(
            username="admin_test",
            full_name="Admin Test",
            role="admin"
        )
        admin.set_password("12345678")

        # Tao tai khoan Manager
        manager = User(
            username="manager_test",
            full_name="Manager Test",
            role="manager"
        )
        manager.set_password("12345678")

        # Tao tai khoan Employee
        employee = User(
            username="employee_test",
            full_name="Employee Test",
            role="employee"
        )
        employee.set_password("12345678")

        db.session.add_all([
            admin,
            manager,
            employee
        ])

        db.session.commit()

        with app.test_client() as test_client:

            yield test_client

        db.session.remove()
        db.drop_all()


# Ham dang nhap dung de kiem thu
def login(client, username):

    return client.post(
        "/login",
        json={
            "username": username,
            "password": "12345678"
        }
    )


# TEST 1: Admin dang nhap thanh cong
def test_admin_login(client):

    response = login(client, "admin_test")

    assert response.status_code == 200


# TEST 2: Admin duoc phep truy cap trang quan tri
def test_admin_access(client):

    login(client, "admin_test")

    response = client.get("/admin")

    assert response.status_code == 200


# TEST 3: Employee khong duoc truy cap trang Admin
def test_employee_cannot_access_admin(client):

    login(client, "employee_test")

    response = client.get("/admin")

    assert response.status_code == 403


# TEST 4: Manager duoc phep quan ly san pham
def test_manager_can_manage_products(client):

    login(client, "manager_test")

    response = client.get("/manage-products")

    assert response.status_code == 200


# TEST 5: Employee khong duoc quan ly san pham
def test_employee_cannot_manage_products(client):

    login(client, "employee_test")

    response = client.get("/manage-products")

    assert response.status_code == 403


# TEST 6: Ca ba vai tro deu xem duoc san pham
def test_all_roles_can_view_products(client):

    usernames = [
        "admin_test",
        "manager_test",
        "employee_test"
    ]

    for username in usernames:

        login(client, username)

        response = client.get("/view-products")

        assert response.status_code == 200


# TEST 7: Nguoi chua dang nhap khong duoc xem profile
def test_unauthorized_access(client):

    response = client.get("/profile")

    assert response.status_code == 401


# TEST 8: Employee khong duoc xem danh sach tai khoan
def test_employee_cannot_view_users(client):

    login(client, "employee_test")

    response = client.get("/admin/users")

    assert response.status_code == 403
