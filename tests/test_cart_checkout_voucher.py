import os
from datetime import datetime, timedelta, timezone

import pytest

os.environ["DATABASE_URL"] = "sqlite://"

import app as aodai_app
from models import AoDaiProduct, Order, Voucher, db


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


def _login_as(client, username, password):
    res = client.post("/api/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200
    return res


def test_vn_phone_and_email_validation(client):
    prods = client.get("/api/store/products").get_json()["products"]
    p = prods[0]

    for bad_phone in ("123456", "0123456789", "090912345", "09091234567", "abc0909111"):
        res = client.post(
            "/api/store/checkout",
            json={
                "ho_ten": "Khách Test",
                "so_dien_thoai": bad_phone,
                "dia_chi_giao": "10 Lê Lợi, Huế",
                "items": [{"product_id": p["id"], "so_luong": 1}],
            },
        )
        assert res.status_code == 400
        assert res.get_json()["success"] is False

    # Sai định dạng email phải trả 400
    bad_email = client.post(
        "/api/store/checkout",
        json={
            "ho_ten": "Khách Test",
            "so_dien_thoai": "0909111222",
            "email": "khong-hop-le",
            "dia_chi_giao": "10 Lê Lợi, Huế",
            "items": [{"product_id": p["id"], "so_luong": 1}],
        },
    )
    assert bad_email.status_code == 400

    # Chuẩn hóa +84 / dấu cách vẫn hợp lệ
    ok = client.post(
        "/api/store/checkout",
        json={
            "ho_ten": "Trần Thanh Huyền",
            "so_dien_thoai": "+84 909-111-222",
            "email": "huyen@example.com",
            "dia_chi_giao": "10 Lê Lợi, Huế",
            "items": [{"product_id": p["id"], "so_luong": 1}],
        },
    )
    assert ok.status_code == 201
    assert ok.get_json()["order"]["so_dien_thoai_nhan"] == "0909111222"


def test_shipping_fee_and_free_shipping_threshold(client):
    prods = client.get("/api/store/products").get_json()["products"]
    cheap_prod = next(p for p in prods if p["gia_ban"] < 1500000)
    high_prod = next(p for p in prods if p["gia_ban"] >= 1500000)

    # Đơn < 1.5M tính phí ship 30.000đ
    r1 = client.post(
        "/api/store/checkout",
        json={
            "ho_ten": "Khách A",
            "so_dien_thoai": "0912345678",
            "dia_chi_giao": "Huế",
            "items": [{"product_id": cheap_prod["id"], "so_luong": 1}],
        },
    )
    assert r1.status_code == 201
    o1 = r1.get_json()["order"]
    assert o1["phi_ship"] == 30000
    assert o1["thanh_toan"] == cheap_prod["gia_ban"] + 30000

    # Đơn >= 1.5M được miễn phí ship
    r2 = client.post(
        "/api/store/checkout",
        json={
            "ho_ten": "Khách B",
            "so_dien_thoai": "0987654321",
            "dia_chi_giao": "Đà Nẵng",
            "items": [{"product_id": high_prod["id"], "so_luong": 1}],
        },
    )
    assert r2.status_code == 201
    o2 = r2.get_json()["order"]
    assert o2["phi_ship"] == 0
    assert o2["thanh_toan"] == high_prod["gia_ban"]


def test_voucher_db_admin_crud_expiry_and_usage_limit(client):
    # Nhân viên (staff) không có quyền quản lý voucher
    _login_as(client, "staff", "Staff@123")
    assert client.get("/api/admin/vouchers").status_code == 403
    assert client.post("/api/admin/vouchers", json={"code": "NOPE", "value": 10000}).status_code == 403

    # Admin tạo voucher giới hạn 1 lượt dùng
    _login_as(client, "admin", "Admin@123")
    tomorrow = (datetime.now(timezone.utc) + timedelta(days=2)).strftime("%Y-%m-%d")
    create_res = client.post(
        "/api/admin/vouchers",
        json={
            "code": "VIPONE",
            "discount_type": "fixed",
            "value": 80000,
            "min_order": 500000,
            "usage_limit": 1,
            "expires_at": tomorrow,
            "is_active": True,
        },
    )
    assert create_res.status_code == 201
    v_id = create_res.get_json()["voucher"]["id"]

    # Voucher đang hiển thị ở danh sách công khai
    pub = client.get("/api/store/vouchers").get_json()["vouchers"]
    assert any(v["code"] == "VIPONE" for v in pub)

    # Dùng voucher lần 1 -> thành công, used_count tăng lên 1
    prods = client.get("/api/store/products").get_json()["products"]
    p1 = prods[0]
    first_order = client.post(
        "/api/store/checkout",
        json={
            "ho_ten": "Khách 1",
            "so_dien_thoai": "0905111222",
            "dia_chi_giao": "Hà Nội",
            "ma_giam_gia": "VIPONE",
            "items": [{"product_id": p1["id"], "so_luong": 1}],
        },
    )
    assert first_order.status_code == 201
    assert first_order.get_json()["order"]["giam_gia"] == 80000

    # Dùng voucher lần 2 -> bị chặn vì hết lượt
    check_exhausted = client.post(
        "/api/store/voucher", json={"code": "VIPONE", "subtotal": 2000000}
    )
    assert check_exhausted.status_code == 400
    assert "hết lượt" in check_exhausted.get_json()["message"].lower()

    # Tạo voucher đã hết hạn -> bị chặn
    yesterday = (datetime.now(timezone.utc) - timedelta(days=2)).strftime("%Y-%m-%d")
    exp_res = client.post(
        "/api/admin/vouchers",
        json={
            "code": "EXPIRED99",
            "discount_type": "percent",
            "value": 15,
            "expires_at": yesterday,
        },
    )
    assert exp_res.status_code == 201
    check_exp = client.post("/api/store/voucher", json={"code": "EXPIRED99", "subtotal": 2000000})
    assert check_exp.status_code == 400
    assert "hết hạn" in check_exp.get_json()["message"].lower()

    # Bật/tắt & sửa & xóa voucher
    upd = client.put(f"/api/admin/vouchers/{v_id}", json={"usage_limit": 5, "value": 90000})
    assert upd.status_code == 200
    assert upd.get_json()["voucher"]["value"] == 90000

    tog = client.put(f"/api/admin/vouchers/{v_id}/toggle")
    assert tog.status_code == 200
    assert tog.get_json()["voucher"]["is_active"] is False

    check_disabled = client.post("/api/store/voucher", json={"code": "VIPONE", "subtotal": 2000000})
    assert check_disabled.status_code == 400
    assert "tạm ngưng" in check_disabled.get_json()["message"].lower()

    dele = client.delete(f"/api/admin/vouchers/{v_id}")
    assert dele.status_code == 200
    with aodai_app.app.app_context():
        assert db.session.get(Voucher, v_id) is None


def test_cart_sync_detects_price_stock_and_out_of_stock(client):
    with aodai_app.app.app_context():
        p1 = AoDaiProduct.query.filter_by(ma_sp="AD001").first()
        p2 = AoDaiProduct.query.filter_by(ma_sp="AD002").first()
        p3 = AoDaiProduct.query.filter_by(ma_sp="AD005").first()
        p1_id, p2_id, p3_id = p1.id, p2.id, p3.id
        p1.gia_ban = 1550000  # đổi giá
        p2.so_luong_ton = 2   # giảm tồn kho xuống 2
        p3.so_luong_ton = 0   # hết hàng
        db.session.commit()

    res = client.post(
        "/api/store/cart/sync",
        json={
            "items": [
                {"product_id": p1_id, "so_luong": 1, "gia_ban": 1450000},
                {"product_id": p2_id, "so_luong": 5, "gia_ban": 1150000},
                {"product_id": p3_id, "so_luong": 1, "gia_ban": 2350000},
            ]
        },
    )
    assert res.status_code == 200
    data = res.get_json()
    assert data["has_changes"] is True
    assert len(data["warnings"]) >= 3

    by_id = {item["product_id"]: item for item in data["items"]}
    assert by_id[p1_id]["price_changed"] is True
    assert by_id[p1_id]["gia_ban"] == 1550000
    assert by_id[p2_id]["stock_adjusted"] is True
    assert by_id[p2_id]["so_luong"] == 2
    assert by_id[p3_id]["out_of_stock"] is True


def test_checkout_five_plus_items_gift_wrap_and_vietqr(client):
    prods = client.get("/api/store/products").get_json()["products"][:5]
    items_payload = [{"product_id": p["id"], "so_luong": 1} for p in prods]
    expected_subtotal = sum(p["gia_ban"] for p in prods)

    res = client.post(
        "/api/store/checkout",
        json={
            "ho_ten": "Lê Ngọc Huyền",
            "so_dien_thoai": "0398123456",
            "email": "ngochuyen@example.com",
            "dia_chi_giao": "88 Trần Hưng Đạo, TP. Huế",
            "phuong_thuc_tt": "Chuyển khoản ngân hàng",
            "goi_qua": True,
            "loi_chuc_thiep": "Chúc mừng năm mới an khang thịnh vượng!",
            "ghi_chu": "Giao buổi sáng",
            "ma_giam_gia": "AODAI10",
            "items": items_payload,
        },
    )
    assert res.status_code == 201
    body = res.get_json()
    order = body["order"]
    bank = body["bank_transfer"]

    assert len(order["items"]) == 5
    assert order["phi_ship"] == 0  # tổng 5 món chắc chắn >= 1.5M
    assert order["giam_gia"] == min(round(expected_subtotal * 0.1, 0), 500000)
    assert order["thanh_toan"] == expected_subtotal - order["giam_gia"]
    assert order["goi_qua"] is True
    assert "an khang" in order["loi_chuc_thiep"]
    assert "Gói quà" in order["ghi_chu"]

    # VietQR URL tự động theo số tiền & mã đơn
    assert "img.vietqr.io" in bank["qr_url"]
    assert order["ma_don_hang"] in bank["transfer_content"]
    assert bank["amount"] == order["thanh_toan"]

    with aodai_app.app.app_context():
        saved = db.session.get(Order, order["id"])
        assert saved is not None
        assert saved.goi_qua is True


def test_mid_checkout_out_of_stock_and_malformed_inputs_never_500(client):
    prods = client.get("/api/store/products").get_json()["products"]
    p = next(x for x in prods if x["so_luong_ton"] == 2)  # AD005 tồn 2

    # Mua hết 2 chiếc
    ok = client.post(
        "/api/store/checkout",
        json={
            "ho_ten": "Người mua 1",
            "so_dien_thoai": "0911222333",
            "dia_chi_giao": "TP.HCM",
            "items": [{"product_id": p["id"], "so_luong": 2}],
        },
    )
    assert ok.status_code == 201

    # Người mua thứ 2 mua tiếp -> báo 400 hết hàng, không 500
    fail = client.post(
        "/api/store/checkout",
        json={
            "ho_ten": "Người mua 2",
            "so_dien_thoai": "0922333444",
            "dia_chi_giao": "Hà Nội",
            "items": [{"product_id": p["id"], "so_luong": 1}],
        },
    )
    assert fail.status_code == 400

    # Dữ liệu sai kiểu / malformed JSON -> luôn trả 400, tuyệt đối không lỗi 500
    bad_requests = [
        ("/api/store/checkout", "not-json", "text/plain"),
        ("/api/store/checkout", '["array"]', "application/json"),
        ("/api/store/voucher", '{"code": ["bad"], "subtotal": "abc"}', "application/json"),
        ("/api/store/cart/sync", '{"items": "not-a-list"}', "application/json"),
        (
            "/api/store/checkout",
            '{"ho_ten": {"nested": 1}, "so_dien_thoai": 123, "dia_chi_giao": "HN", "items": ["x"]}',
            "application/json",
        ),
    ]
    for path, raw_body, content_type in bad_requests:
        resp = client.post(path, data=raw_body, content_type=content_type)
        assert resp.status_code == 400, f"Expected 400 for {path} with {raw_body}, got {resp.status_code}"


def test_checkout_vat_and_auto_gift_box_from_5_aodai(client):
    prods = client.get("/api/store/products").get_json()["products"]
    p1 = prods[0]

    # Mua 5 áo dài kèm thuế VAT 8% (không tick goi_qua vẫn tự động tặng kèm hộp quà)
    res = client.post(
        "/api/store/checkout",
        json={
            "ho_ten": "Nguyễn Thảo My",
            "so_dien_thoai": "0905888777",
            "dia_chi_giao": "22 Lê Lợi, Huế",
            "phuong_thuc_tt": "Chuyển khoản ngân hàng",
            "apply_vat": True,
            "vat_rate": 8,
            "goi_qua": False,
            "ma_giam_gia": "CHAOBAO",
            "items": [
                {"product_id": p1["id"], "so_luong": 3, "kich_co": "M"},
                {"product_id": p1["id"], "so_luong": 2, "kich_co": "L"},
            ],
        },
    )
    assert res.status_code == 201
    body = res.get_json()
    order = body["order"]
    subtotal = p1["gia_ban"] * 5
    taxable = subtotal - 50000
    expected_vat = round(taxable * 0.08, 0)

    assert body["auto_gift_bonus"] is True
    assert order["goi_qua"] is True
    assert order["vat_rate"] == 8.0
    assert order["thue_vat"] == expected_vat
    assert order["thanh_toan"] == taxable + expected_vat
    assert body["bank_transfer"]["amount"] == order["thanh_toan"]


def test_cart_sync_preserves_size_and_thumbnail_and_voucher_progress(client):
    prods = client.get("/api/store/products").get_json()["products"]
    p1 = prods[0]

    sync = client.post(
        "/api/store/cart/sync",
        json={
            "items": [
                {"product_id": p1["id"], "kich_co": "S", "so_luong": 1, "gia_ban": p1["gia_ban"]},
                {"product_id": p1["id"], "kich_co": "XL", "so_luong": 1, "gia_ban": p1["gia_ban"]},
            ]
        },
    )
    assert sync.status_code == 200
    sdata = sync.get_json()
    assert len(sdata["items"]) == 2
    sizes = {it["kich_co"] for it in sdata["items"]}
    assert sizes == {"S", "XL"}
    assert "image_url" in sdata["items"][0]
    assert sdata["vat_rate"] == 8.0
    assert sdata["free_gift_qty_threshold"] == 5

    # Kiểm tra thanh tiến độ & badge "Sắp hết lượt" trong Admin Voucher
    _login_as(client, "admin", "Admin@123")
    cr = client.post(
        "/api/admin/vouchers",
        json={"code": "NEAROUT", "discount_type": "fixed", "value": 30000, "usage_limit": 5},
    )
    assert cr.status_code == 201
    v = cr.get_json()["voucher"]
    assert v["status_code"] == "almost_exhausted"
    assert v["status_label"] == "Sắp hết lượt"
    assert v["usage_percent"] == 0.0


def test_cart_sync_preserves_custom_sizes_and_shares_stock(client):
    with aodai_app.app.app_context():
        p1 = AoDaiProduct.query.filter_by(ma_sp="AD001").first()
        p1_id = p1.id
        p1.so_luong_ton = 4
        db.session.commit()

    res = client.post(
        "/api/store/cart/sync",
        json={
            "items": [
                {"product_id": p1_id, "kich_co": "S", "so_luong": 2, "gia_ban": 1450000},
                {"product_id": p1_id, "kich_co": "L", "so_luong": 3, "gia_ban": 1450000},
            ]
        },
    )
    assert res.status_code == 200
    data = res.get_json()
    items = data["items"]
    assert len(items) == 2
    assert items[0]["kich_co"] == "S"
    assert items[0]["so_luong"] == 2
    assert items[1]["kich_co"] == "L"
    assert items[1]["so_luong"] == 2  # Tổng tồn chỉ còn 4 -> dòng 2 tự điều chỉnh xuống 2
    assert items[1]["stock_adjusted"] is True
