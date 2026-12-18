import os

import pytest

os.environ["DATABASE_URL"] = "sqlite://"

import app as aodai_app
from models import AoDaiProduct, db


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


def test_homepage_and_store_catalog(client):
    res = client.get("/")
    assert res.status_code == 200
    assert "Tiệm Áo Dài Di Sản".encode("utf-8") in res.data

    res = client.get("/api/store/products")
    assert res.status_code == 200
    data = res.get_json()
    assert data["success"] is True
    assert len(data["products"]) >= 9
    assert len(data["featured_products"]) == 3


def test_voucher_validation(client):
    res = client.post("/api/store/voucher", json={"code": "AODAI10", "subtotal": 2000000})
    assert res.status_code == 200
    assert res.get_json()["discount"] == 200000

    res = client.post("/api/store/voucher", json={"code": "INVALID", "subtotal": 2000000})
    assert res.status_code == 400


def test_multi_item_cart_checkout_and_lookup_and_cancel_restore(client):
    prods = client.get("/api/store/products").get_json()["products"]
    p1, p2 = prods[0], prods[1]
    stock1_before = p1["so_luong_ton"]
    stock2_before = p2["so_luong_ton"]

    # Checkout vượt tồn kho phải báo lỗi
    bad = client.post(
        "/api/store/checkout",
        json={
            "ho_ten": "Khách Test",
            "so_dien_thoai": "0909111222",
            "dia_chi_giao": "Hà Nội",
            "items": [{"product_id": p1["id"], "so_luong": stock1_before + 5}],
        },
    )
    assert bad.status_code == 400

    # Checkout hợp lệ 2 sản phẩm + mã giảm giá CHAOBAO (-50k)
    res = client.post(
        "/api/store/checkout",
        json={
            "ho_ten": "Nguyễn Minh Thư",
            "so_dien_thoai": "0909111222",
            "email": "thu@example.com",
            "dia_chi_giao": "123 Nguyễn Huệ, Q1, TP.HCM",
            "phuong_thuc_tt": "Thanh toán khi nhận hàng (COD)",
            "ma_giam_gia": "CHAOBAO",
            "items": [
                {"product_id": p1["id"], "so_luong": 2},
                {"product_id": p2["id"], "so_luong": 1},
            ],
        },
    )
    assert res.status_code == 201
    order = res.get_json()["order"]
    assert order["kenh_ban"] == "Online"
    assert order["giam_gia"] == 50000
    assert len(order["items"]) == 2
    expected_subtotal = p1["gia_ban"] * 2 + p2["gia_ban"]
    assert order["thanh_toan"] == expected_subtotal - 50000

    # Kiểm tra tồn kho đã trừ chính xác
    with aodai_app.app.app_context():
        assert db.session.get(AoDaiProduct, p1["id"]).so_luong_ton == stock1_before - 2
        assert db.session.get(AoDaiProduct, p2["id"]).so_luong_ton == stock2_before - 1

    # Tra cứu theo mã đơn & theo SĐT
    lookup1 = client.get(f"/api/store/orders/lookup?q={order['ma_don_hang']}")
    assert lookup1.status_code == 200
    assert len(lookup1.get_json()["orders"]) == 1

    lookup2 = client.get("/api/store/orders/lookup?q=0909111222")
    assert lookup2.status_code == 200
    assert len(lookup2.get_json()["orders"]) == 1

    # Admin đăng nhập, hủy đơn -> hoàn kho, khôi phục đơn -> trừ kho lại
    login = client.post("/api/auth/login", json={"username": "admin", "password": "Admin@123"})
    assert login.status_code == 200

    cancel = client.put(f"/api/orders/{order['id']}/status", json={"trang_thai": "Đã hủy"})
    assert cancel.status_code == 200
    with aodai_app.app.app_context():
        assert db.session.get(AoDaiProduct, p1["id"]).so_luong_ton == stock1_before
        assert db.session.get(AoDaiProduct, p2["id"]).so_luong_ton == stock2_before

    restore = client.put(f"/api/orders/{order['id']}/status", json={"trang_thai": "Đã xác nhận"})
    assert restore.status_code == 200
    with aodai_app.app.app_context():
        assert db.session.get(AoDaiProduct, p1["id"]).so_luong_ton == stock1_before - 2
        assert db.session.get(AoDaiProduct, p2["id"]).so_luong_ton == stock2_before - 1


def test_role_permissions(client):
    login = client.post("/api/auth/login", json={"username": "staff", "password": "Staff@123"})
    assert login.status_code == 200

    # Staff không có quyền xem tài khoản hay tạo sản phẩm
    assert client.get("/api/admin/users").status_code == 403
    assert client.post("/api/products", json={"ma_sp": "AD999", "ten_sp": "Test", "gia_ban": 500000}).status_code == 403


def test_price_range_filter_and_image_url(client):
    under = client.get("/api/store/products?price_range=under_1m").get_json()["products"]
    mid = client.get("/api/store/products?price_range=1m_2m").get_json()["products"]
    over = client.get("/api/store/products?price_range=over_2m").get_json()["products"]

    assert len(under) >= 1 and all(p["gia_ban"] < 1000000 for p in under)
    assert len(mid) >= 1 and all(1000000 <= p["gia_ban"] <= 2000000 for p in mid)
    assert len(over) >= 1 and all(p["gia_ban"] > 2000000 for p in over)

    login = client.post("/api/auth/login", json={"username": "admin", "password": "Admin@123"})
    assert login.status_code == 200
    created = client.post(
        "/api/products",
        json={
            "ma_sp": "AD099",
            "ten_sp": "Áo Dài Ảnh Test",
            "gia_ban": 1500000,
            "so_luong_ton": 5,
            "image_url": "https://example.com/aodai.jpg",
        },
    )
    assert created.status_code == 201
    assert created.get_json()["product"]["image_url"] == "https://example.com/aodai.jpg"


def test_checkout_same_product_with_different_sizes(client):
    p1 = client.get("/api/store/products").get_json()["products"][0]
    stock_before = p1["so_luong_ton"]

    res = client.post(
        "/api/store/checkout",
        json={
            "ho_ten": "Trần Thanh Mai",
            "so_dien_thoai": "0911223344",
            "dia_chi_giao": "TP. Huế",
            "items": [
                {"product_id": p1["id"], "so_luong": 1, "kich_co": "S"},
                {"product_id": p1["id"], "so_luong": 2, "kich_co": "XL"},
            ],
        },
    )
    assert res.status_code == 201
    order = res.get_json()["order"]
    assert len(order["items"]) == 2
    sizes = {it["kich_co"]: it["so_luong"] for it in order["items"]}
    assert sizes == {"S": 1, "XL": 2}
    with aodai_app.app.app_context():
        assert db.session.get(AoDaiProduct, p1["id"]).so_luong_ton == stock_before - 3


def test_product_reviews_and_material_color_filters(client):
    catalog = client.get("/api/store/products").get_json()
    assert len(catalog["materials"]) >= 1
    assert len(catalog["colors"]) >= 1
    p1 = catalog["products"][0]

    # Lọc theo chất liệu & màu sắc
    mat_res = client.get(f"/api/store/products?chat_lieu={p1['chat_lieu']}").get_json()
    assert len(mat_res["products"]) >= 1
    assert all(p["chat_lieu"] == p1["chat_lieu"] for p in mat_res["products"])

    color_res = client.get(f"/api/store/products?mau_sac={p1['mau_sac']}").get_json()
    assert len(color_res["products"]) >= 1
    assert all(p["mau_sac"] == p1["mau_sac"] for p in color_res["products"])

    # Chấm sao ngoài 1..5 phải báo 400
    bad_rv = client.post(
        f"/api/store/products/{p1['id']}/reviews",
        json={"ten_khach": "Khách A", "so_sao": 6, "binh_luan": "Quá tốt"},
    )
    assert bad_rv.status_code == 400

    # Gửi 2 đánh giá hợp lệ (5 sao và 4 sao -> TB 4.5)
    r1 = client.post(
        f"/api/store/products/{p1['id']}/reviews",
        json={"ten_khach": "Ngọc Lan", "so_sao": 5, "binh_luan": "Vải lụa rất mát và tôn dáng!"},
    )
    assert r1.status_code == 201
    r2 = client.post(
        f"/api/store/products/{p1['id']}/reviews",
        json={"ten_khach": "Minh Anh", "so_sao": 4, "binh_luan": "Giao hàng nhanh, màu đẹp."},
    )
    assert r2.status_code == 201
    assert r2.get_json()["avg_rating"] == 4.5
    assert r2.get_json()["review_count"] == 2

    rv_list = client.get(f"/api/store/products/{p1['id']}/reviews").get_json()
    assert rv_list["review_count"] == 2
    assert len(rv_list["reviews"]) == 2


def test_upload_product_image_from_folder(client):
    import io

    # Chưa đăng nhập -> 401
    unauth = client.post(
        "/api/products/upload-image",
        data={"image": (io.BytesIO(b"fake-png-bytes"), "ao_dai.png")},
        content_type="multipart/form-data",
    )
    assert unauth.status_code == 401

    # Staff không có quyền -> 403
    client.post("/api/auth/login", json={"username": "staff", "password": "Staff@123"})
    forbid = client.post(
        "/api/products/upload-image",
        data={"image": (io.BytesIO(b"fake-png-bytes"), "ao_dai.png")},
        content_type="multipart/form-data",
    )
    assert forbid.status_code == 403

    # Admin upload sai định dạng (.txt) -> 400
    client.post("/api/auth/login", json={"username": "admin", "password": "Admin@123"})
    bad_ext = client.post(
        "/api/products/upload-image",
        data={"image": (io.BytesIO(b"hello"), "notes.txt")},
        content_type="multipart/form-data",
    )
    assert bad_ext.status_code == 400

    # Admin upload ảnh hợp lệ (.png) -> 201
    ok = client.post(
        "/api/products/upload-image",
        data={"image": (io.BytesIO(b"\x89PNG\r\n\x1a\nfake"), "ao_dai_dep.png")},
        content_type="multipart/form-data",
    )
    assert ok.status_code == 201
    payload = ok.get_json()
    assert payload["image_url"].startswith("/static/uploads/products/")

    # Dọn file tạm vừa tạo trong test
    saved_file = os.path.join(
        aodai_app.app.root_path, "static", "uploads", "products", payload["filename"]
    )
    assert os.path.exists(saved_file)
    os.remove(saved_file)
