import os

import pytest

os.environ["DATABASE_URL"] = "sqlite://"

import app as aodai_app
from models import AoDaiProduct, Customer, Order, db


@pytest.fixture
def client():
    aodai_app.app.config["TESTING"] = True
    aodai_app.app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite://"

    with aodai_app.app.app_context():
        db.drop_all()
        aodai_app.seed_data()
        with aodai_app.app.test_client() as test_client:
            yield test_client
        db.session.remove()
        db.drop_all()


def login_admin(test_client):
    res = test_client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "Admin@123"},
    )
    assert res.status_code == 200


def test_index_contains_day1_order_ui_elements(client):
    html = client.get("/").get_data(as_text=True)
    assert 'id="adminOrderSearch"' in html
    assert 'id="posOrderModal"' in html
    assert 'id="adminOrderDetailModal"' in html


def test_create_pos_order_multiple_products_and_walk_in_customer(client):
    login_admin(client)
    products = client.get("/api/products").get_json()["products"]
    p1, p2 = products[0], products[1]

    res = client.post(
        "/api/orders",
        json={
            "ten_khach_hang": "Trần Bảo Ngọc",
            "so_dien_thoai_nhan": "0933444555",
            "dia_chi_giao": "Mua tại cửa hàng",
            "giam_gia": 50000,
            "items": [
                {"product_id": p1["id"], "so_luong": 2},
                {"product_id": p2["id"], "so_luong": 1},
            ],
        },
    )
    data = res.get_json()
    assert res.status_code == 201
    assert data["success"] is True
    order = data["order"]
    assert order["kenh_ban"] == "Tại quầy"
    assert len(order["items"]) == 2
    assert order["thanh_toan"] == p1["gia_ban"] * 2 + p2["gia_ban"] - 50000

    with aodai_app.app.app_context():
        assert db.session.get(AoDaiProduct, p1["id"]).so_luong_ton == p1["so_luong_ton"] - 2
        assert db.session.get(AoDaiProduct, p2["id"]).so_luong_ton == p2["so_luong_ton"] - 1


def test_create_pos_order_rejects_duplicate_and_insufficient_stock(client):
    login_admin(client)
    products = client.get("/api/products").get_json()["products"]
    p1 = products[0]
    customers = client.get("/api/customers").get_json()["customers"]
    c1 = customers[0]

    dup = client.post(
        "/api/orders",
        json={
            "khach_hang_id": c1["id"],
            "so_dien_thoai_nhan": "0912345678",
            "dia_chi_giao": "Tại quầy",
            "items": [
                {"product_id": p1["id"], "so_luong": 1},
                {"product_id": p1["id"], "so_luong": 1},
            ],
        },
    )
    assert dup.status_code == 400

    over = client.post(
        "/api/orders",
        json={
            "khach_hang_id": c1["id"],
            "so_dien_thoai_nhan": "0912345678",
            "dia_chi_giao": "Tại quầy",
            "items": [{"product_id": p1["id"], "so_luong": p1["so_luong_ton"] + 5}],
        },
    )
    assert over.status_code == 400
    with aodai_app.app.app_context():
        assert Order.query.count() == 0


def test_search_admin_orders_by_code_name_and_phone_and_detail(client):
    login_admin(client)
    products = client.get("/api/products").get_json()["products"]
    p1, p2 = products[0], products[1]

    o1 = client.post(
        "/api/orders",
        json={
            "ten_khach_hang": "Nguyễn Thị Mai",
            "so_dien_thoai_nhan": "0911222333",
            "items": [{"product_id": p1["id"], "so_luong": 1}],
        },
    ).get_json()["order"]

    o2 = client.post(
        "/api/orders",
        json={
            "ten_khach_hang": "Lê Hoàng Nam",
            "so_dien_thoai_nhan": "0966777888",
            "items": [{"product_id": p2["id"], "so_luong": 1}],
        },
    ).get_json()["order"]

    by_code = client.get(f"/api/orders?q={o1['ma_don_hang']}").get_json()["orders"]
    assert len(by_code) == 1 and by_code[0]["id"] == o1["id"]

    by_name = client.get("/api/orders?q=Hoàng Nam").get_json()["orders"]
    assert len(by_name) == 1 and by_name[0]["id"] == o2["id"]

    by_phone = client.get("/api/orders?q=0911222").get_json()["orders"]
    assert len(by_phone) == 1 and by_phone[0]["id"] == o1["id"]

    detail = client.get(f"/api/orders/{o1['id']}")
    assert detail.status_code == 200
    assert detail.get_json()["order"]["ma_don_hang"] == o1["ma_don_hang"]
    assert len(detail.get_json()["order"]["items"]) == 1

    assert client.get("/api/orders/999999").status_code == 404
