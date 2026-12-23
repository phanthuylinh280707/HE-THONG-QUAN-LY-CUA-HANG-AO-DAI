import os

import pytest

os.environ["DATABASE_URL"] = "sqlite://"

import app as aodai_app
from models import AoDaiProduct, Customer, Order, StockLog, db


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
    with aodai_app.app.app_context():
        c1 = Customer.query.first()
        assert c1 is not None
        customer_id = c1.id
        initial_order_count = Order.query.count()

    dup = client.post(
        "/api/orders",
        json={
            "khach_hang_id": customer_id,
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
            "khach_hang_id": customer_id,
            "so_dien_thoai_nhan": "0912345678",
            "dia_chi_giao": "Tại quầy",
            "items": [{"product_id": p1["id"], "so_luong": p1["so_luong_ton"] + 5}],
        },
    )
    assert over.status_code == 400
    with aodai_app.app.app_context():
        assert Order.query.count() == initial_order_count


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


def test_day2_invoice_and_stepper_assets_present(client):
    html = client.get("/").get_data(as_text=True)
    assert 'id="printInvoiceArea"' in html

    js_text = client.get("/static/js/app.js").get_data(as_text=True)
    assert "renderOrderProgressStepper" in js_text
    assert "cancelTrackedOrder" in js_text
    assert "printOrderInvoice" in js_text

    css_text = client.get("/static/css/style.css").get_data(as_text=True)
    assert ".order-stepper" in css_text
    assert "@media print" in css_text


def test_customer_self_cancel_pending_order_restores_stock(client):
    products = client.get("/api/store/products").get_json()["products"]
    p1 = products[0]
    stock_before = p1["so_luong_ton"]

    checkout = client.post(
        "/api/store/checkout",
        json={
            "ho_ten": "Khách Tự Hủy",
            "so_dien_thoai": "0905111222",
            "dia_chi_giao": "10 Trần Phú, Huế",
            "items": [{"product_id": p1["id"], "so_luong": 2}],
        },
    )
    assert checkout.status_code == 201
    code = checkout.get_json()["order"]["ma_don_hang"]

    with aodai_app.app.app_context():
        assert db.session.get(AoDaiProduct, p1["id"]).so_luong_ton == stock_before - 2

    cancel_res = client.post(
        f"/api/store/orders/{code}/cancel",
        json={"so_dien_thoai": "0905111222", "ly_do": "Đổi màu khác"},
    )
    assert cancel_res.status_code == 200
    assert cancel_res.get_json()["order"]["trang_thai"] == "Đã hủy"

    with aodai_app.app.app_context():
        assert db.session.get(AoDaiProduct, p1["id"]).so_luong_ton == stock_before
        log = StockLog.query.filter_by(
            ma_tham_chieu=code, loai_bien_dong="HOAN_KHO_HUY_DON"
        ).first()
        assert log is not None and log.so_luong_thay_doi == 2

    cancel_again = client.post(
        f"/api/store/orders/{code}/cancel",
        json={"so_dien_thoai": "0905111222"},
    )
    assert cancel_again.status_code == 400



def test_customer_self_cancel_rejects_wrong_phone_and_non_pending(client):
    products = client.get("/api/store/products").get_json()["products"]
    p1 = products[0]

    checkout = client.post(
        "/api/store/checkout",
        json={
            "ho_ten": "Khách xác nhận",
            "so_dien_thoai": "0905111333",
            "dia_chi_giao": "10 Trần Phú, Huế",
            "items": [{"product_id": p1["id"], "so_luong": 1}],
        },
    )
    assert checkout.status_code == 201
    code = checkout.get_json()["order"]["ma_don_hang"]

    # Hủy đơn với số điện thoại sai
    wrong_phone = client.post(
        f"/api/store/orders/{code}/cancel",
        json={"so_dien_thoai": "0999999999"},
    )
    assert wrong_phone.status_code == 403

    # Đăng nhập admin và chuyển đơn qua các trạng thái hợp lệ
    login_admin(client)

    order = client.get(f"/api/orders/{checkout.get_json()['order']['id']}")
    assert order.status_code == 200
    order_id = order.get_json()["order"]["id"]

    for status in ["Đã xác nhận", "Đang chuẩn bị hàng", "Đang giao hàng"]:
        upd = client.put(
            f"/api/orders/{order_id}/status",
            json={"trang_thai": status},
        )
        assert upd.status_code == 200, upd.get_json()

    # Đơn đã giao không được khách tự hủy
    non_pending = client.post(
        f"/api/store/orders/{code}/cancel",
        json={"so_dien_thoai": "0905111333"},
    )
    assert non_pending.status_code == 400


# ==================== KIEM THU CAP NHAT KHACH HANG ====================

def tao_khach_hang_kiem_thu(ma_kh, ho_ten, so_dien_thoai):
    with aodai_app.app.app_context():
        khach_hang = Customer(
            ma_kh=ma_kh,
            ho_ten=ho_ten,
            so_dien_thoai=so_dien_thoai,
            email="test@example.com",
            dia_chi="Hue"
        )
        db.session.add(khach_hang)
        db.session.commit()
        return khach_hang.id


def test_update_customer_success(client):
    login_admin(client)

    customer_id = tao_khach_hang_kiem_thu(
        "KH_UPDATE_01",
        "Nguyen Van An",
        "0901111222"
    )

    response = client.put(
        f"/api/customers/{customer_id}",
        json={
            "ho_ten": "Nguyen Van B",
            "so_dien_thoai": "0901111222",
            "email": "vanb@example.com",
            "dia_chi": "Da Nang"
        }
    )

    assert response.status_code == 200
    data = response.get_json()
    assert data["success"] is True
    assert data["customer"]["ho_ten"] == "Nguyen Van B"
    assert data["customer"]["email"] == "vanb@example.com"
    assert data["customer"]["dia_chi"] == "Da Nang"


def test_update_customer_not_found(client):
    login_admin(client)

    response = client.put(
        "/api/customers/999999",
        json={
            "ho_ten": "Khach hang khong ton tai"
        }
    )

    assert response.status_code == 404
    assert response.get_json()["success"] is False


def test_update_customer_rejects_empty_name(client):
    login_admin(client)

    customer_id = tao_khach_hang_kiem_thu(
        "KH_UPDATE_02",
        "Nguyen Van C",
        "0902222333"
    )

    response = client.put(
        f"/api/customers/{customer_id}",
        json={
            "ho_ten": "   ",
            "so_dien_thoai": "0902222333",
            "email": "",
            "dia_chi": ""
        }
    )

    assert response.status_code == 400
    assert response.get_json()["success"] is False


def test_update_customer_rejects_duplicate_phone(client):
    login_admin(client)

    customer_id_1 = tao_khach_hang_kiem_thu(
        "KH_UPDATE_03",
        "Nguyen Van D",
        "0903333444"
    )

    tao_khach_hang_kiem_thu(
        "KH_UPDATE_04",
        "Nguyen Van E",
        "0904444555"
    )

    response = client.put(
        f"/api/customers/{customer_id_1}",
        json={
            "ho_ten": "Nguyen Van D",
            "so_dien_thoai": "0904444555",
            "email": "d@example.com",
            "dia_chi": "Hue"
        }
    )

    assert response.status_code == 409
    assert response.get_json()["success"] is False
