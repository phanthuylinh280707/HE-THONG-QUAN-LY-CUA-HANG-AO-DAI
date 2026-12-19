
import pytest

from app import app, db, User
from models import Customer



@pytest.fixture
def client():

    app.config["TESTING"] = True
    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite://"

    with app.app_context():

        db.drop_all()
        db.create_all()


        admin = User(
            username="admin_test",
            full_name="Admin Test",
            role="admin"
        )
        admin.set_password("12345678")


        manager = User(
            username="manager_test",
            full_name="Manager Test",
            role="manager"
        )
        manager.set_password("12345678")


        employee = User(
            username="employee_test",
            full_name="Employee Test",
            role="employee"
        )
        employee.set_password("12345678")

        db.session.add_all([admin, manager, employee])
        db.session.commit()

        with app.test_client() as test_client:

            yield test_client

        db.session.remove()
        db.drop_all()



def login(client, username):

    return client.post(
        "/api/auth/login",
        json={
            "username": username,
            "password": "12345678"
        }
    )


# TEST 1: Admin dang nhap thanh cong
def test_admin_login(client):

    response = login(client, "admin_test")

    assert response.status_code == 200


# TEST 2: Admin duoc phep xem danh sach tai khoan
def test_admin_access(client):

    login(client, "admin_test")

    response = client.get("/api/admin/users")
    assert response.status_code == 200


# TEST 3: Employee khong duoc xem danh sach tai khoan
def test_employee_cannot_access_admin(client):

    login(client, "employee_test")

    response = client.get("/api/admin/users")
    assert response.status_code == 403


# TEST 4: Manager duoc phep tao san pham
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
            "nguong_toi_thieu": 2
        }
    )

    assert response.status_code == 201


# TEST 5: Employee khong duoc phep tao san pham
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
            "nguong_toi_thieu": 2
        }
    )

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

        response = client.get("/api/products")
        assert response.status_code == 200


# TEST 7: Nguoi chua dang nhap khong duoc xem thong tin ca nhan
def test_unauthorized_access(client):
    response = client.get("/api/auth/me")
    assert response.status_code == 401


# TEST 8: Employee khong duoc xem danh sach tai khoan
def test_employee_cannot_view_users(client):

    login(client, "employee_test")

    response = client.get("/api/admin/users")
    assert response.status_code == 403


# TEST 9: Employee duoc phep cap nhat thong tin khach hang
def test_employee_can_update_customer(client):

    with app.app_context():
        khach_hang = Customer(
            ma_kh="KH_PERMISSION_01",
            ho_ten="Nguyen Van A",
            so_dien_thoai="0901234567",
            email="a@example.com",
            dia_chi="Hue"
        )

        db.session.add(khach_hang)
        db.session.commit()

        customer_id = khach_hang.id

    login(client, "employee_test")

    response = client.put(
        f"/api/customers/{customer_id}",
        json={
            "ho_ten": "Nguyen Van B",
            "so_dien_thoai": "0901234567",
            "email": "b@example.com",
            "dia_chi": "Da Nang"
        }
    )

    assert response.status_code == 200

    data = response.get_json()

    assert data["success"] is True
    assert data["customer"]["ho_ten"] == "Nguyen Van B"