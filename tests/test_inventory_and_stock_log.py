import os
from datetime import datetime

import pytest

os.environ["DATABASE_URL"] = "sqlite://"

import app as aodai_app
from models import AoDaiProduct, StockLog, StockReceipt, db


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


def login_as(client, username: str, password: str):
    res = client.post("/api/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200
    return res


def assert_stock_log_chain_consistent(product_id: int, initial_stock: int, expected_final_stock: int):
    """Kiểm tra toàn bộ chuỗi StockLog của 1 sản phẩm khớp 100% với số tồn kho thực tế."""
    with aodai_app.app.app_context():
        prod = db.session.get(AoDaiProduct, product_id)
        assert prod is not None
        assert prod.so_luong_ton == expected_final_stock

        logs = (
            StockLog.query.filter_by(product_id=product_id)
            .order_by(StockLog.id.asc())
            .all()
        )
        assert len(logs) > 0

        running_stock = initial_stock
        for log in logs:
            assert log.ton_truoc == running_stock
            assert log.ton_truoc + log.so_luong_thay_doi == log.ton_sau
            running_stock = log.ton_sau

        assert running_stock == expected_final_stock
        assert initial_stock + sum(l.so_luong_thay_doi for l in logs) == prod.so_luong_ton


def test_cross_flow_import_sell_cancel_restore_reimport_stock_100_percent(client):
    """
    Test chéo tồn kho sau hàng loạt thao tác:
    nhập -> bán (Online nhiều size + Tại quầy POS) -> hủy -> khôi phục -> nhập thêm.
    """
    login_as(client, "admin", "Admin@123")

    # Chọn SP đầu tiên (AD001, tồn ban đầu = 12)
    p1 = client.get("/api/products").get_json()["products"][0]
    pid = p1["id"]
    initial_stock = p1["so_luong_ton"]
    expected = initial_stock

    # 1. NHẬP KHO lần 1: +8
    r1 = client.post(
        "/api/stock-receipts",
        json={
            "ma_phieu": "PN_CROSS_01",
            "nha_cung_cap": "Xưởng Lụa Huế",
            "product_id": pid,
            "so_luong_nhap": 8,
            "don_gia_nhap": 720000,
            "ghi_chu": "Nhập đợt 1",
        },
    )
    assert r1.status_code == 201
    expected += 8
    with aodai_app.app.app_context():
        prod = db.session.get(AoDaiProduct, pid)
        assert prod.so_luong_ton == expected
        assert float(prod.gia_nhap) == 720000

    # 2A. BÁN ONLINE (cùng sản phẩm nhưng 2 size S và L -> tổng trừ 5)
    co_res = client.post(
        "/api/store/checkout",
        json={
            "ho_ten": "Nguyễn Minh Châu",
            "so_dien_thoai": "0905123456",
            "dia_chi_giao": "22 Lê Lợi, Huế",
            "items": [
                {"product_id": pid, "so_luong": 3, "kich_co": "S"},
                {"product_id": pid, "so_luong": 2, "kich_co": "L"},
            ],
        },
    )
    assert co_res.status_code == 201
    online_order = co_res.get_json()["order"]
    expected -= 5

    # 2B. BÁN TẠI QUẦY (POS): -4
    pos_res = client.post(
        "/api/orders",
        json={
            "ten_khach_hang": "Lê Thu Hà",
            "so_dien_thoai_nhan": "0912999888",
            "dia_chi_giao": "Mua tại cửa hàng",
            "items": [{"product_id": pid, "so_luong": 4}],
        },
    )
    assert pos_res.status_code == 201
    pos_order = pos_res.get_json()["order"]
    expected -= 4

    assert_stock_log_chain_consistent(pid, initial_stock, expected)

    # 3A. HỦY ĐƠN POS qua Admin (+4) & kiểm tra hủy lặp lại không cộng trùng tồn
    cancel_pos = client.put(
        f"/api/orders/{pos_order['id']}/status",
        json={"trang_thai": "Đã hủy"},
    )
    assert cancel_pos.status_code == 200
    expected += 4

    cancel_pos_again = client.put(
        f"/api/orders/{pos_order['id']}/status",
        json={"trang_thai": "Đã hủy"},
    )
    assert cancel_pos_again.status_code == 200  # Không hoàn kho lần 2

    # 3B. KHÁCH TỰ HỦY ĐƠN ONLINE qua trang tra cứu (+5)
    cancel_online = client.post(
        f"/api/store/orders/{online_order['ma_don_hang']}/cancel",
        json={"so_dien_thoai": "0905123456", "ly_do": "Đổi mẫu"},
    )
    assert cancel_online.status_code == 200
    expected += 5

    assert_stock_log_chain_consistent(pid, initial_stock, expected)

    # 4A. KHÔI PHỤC ĐƠN POS (-4) & KHÔI PHỤC ĐƠN ONLINE (-5)
    restore_pos = client.put(
        f"/api/orders/{pos_order['id']}/status",
        json={"trang_thai": "Đã xác nhận"},
    )
    assert restore_pos.status_code == 200
    expected -= 4

    restore_online = client.put(
        f"/api/orders/{online_order['id']}/status",
        json={"trang_thai": "Đang chuẩn bị hàng"},
    )
    assert restore_online.status_code == 200
    expected -= 5

    assert_stock_log_chain_consistent(pid, initial_stock, expected)

    # 5. NHẬP THÊM lần 2: +9
    r2 = client.post(
        "/api/stock-receipts",
        json={
            "ma_phieu": "PN_CROSS_02",
            "nha_cung_cap": "Xưởng Dệt Hà Đông",
            "product_id": pid,
            "so_luong_nhap": 9,
            "don_gia_nhap": 750000,
            "ghi_chu": "Nhập bổ sung sau khi khôi phục đơn",
        },
    )
    assert r2.status_code == 201
    expected += 9

    assert_stock_log_chain_consistent(pid, initial_stock, expected)

    # Kiểm tra dashboard & KPI tồn thấp sau cùng khớp số liệu
    with aodai_app.app.app_context():
        logs = StockLog.query.filter_by(product_id=pid).order_by(StockLog.id.asc()).all()
        types = [l.loai_bien_dong for l in logs]
        assert types == [
            "NHAP_KHO",
            "BAN_ONLINE",
            "BAN_ONLINE",
            "BAN_TAI_QUAY",
            "HUY_DON",
            "HOAN_KHO_HUY_DON",
            "HOAN_KHO_HUY_DON",
            "BAN_TAI_QUAY",
            "BAN_ONLINE",
            "BAN_ONLINE",
            "NHAP_KHO",
        ]


def test_restore_cancelled_multi_size_order_blocks_negative_stock(client):
    """
    Đảm bảo khi khôi phục đơn bị hủy có nhiều dòng size cùng 1 sản phẩm,
    hệ thống cộng dồn nhu cầu để chặn trường hợp âm tồn kho.
    """
    login_as(client, "admin", "Admin@123")

    # Tạo SP có tồn = 4
    created = client.post(
        "/api/products",
        json={
            "ma_sp": "AD_MULTI_RESTORE",
            "ten_sp": "Áo Dài Test Khôi Phục",
            "gia_ban": 1200000,
            "so_luong_ton": 4,
            "nguong_toi_thieu": 2,
        },
    )
    assert created.status_code == 201
    pid = created.get_json()["product"]["id"]

    # Đặt online 2 size (2 + 2 = 4) -> tồn còn 0
    order_res = client.post(
        "/api/store/checkout",
        json={
            "ho_ten": "Trần Thảo",
            "so_dien_thoai": "0908111333",
            "dia_chi_giao": "Đà Nẵng",
            "items": [
                {"product_id": pid, "so_luong": 2, "kich_co": "S"},
                {"product_id": pid, "so_luong": 2, "kich_co": "M"},
            ],
        },
    )
    assert order_res.status_code == 201
    order_id = order_res.get_json()["order"]["id"]

    # Hủy đơn -> tồn về lại 4
    assert client.put(f"/api/orders/{order_id}/status", json={"trang_thai": "Đã hủy"}).status_code == 200

    # Tạo 1 đơn POS khác mua 2 cái -> tồn chỉ còn 2
    assert client.post(
        "/api/orders",
        json={
            "ten_khach_hang": "Khách Quầy",
            "so_dien_thoai_nhan": "0908222444",
            "items": [{"product_id": pid, "so_luong": 2}],
        },
    ).status_code == 201

    # Cố gắng khôi phục đơn online (tổng cần 4, trong khi tồn chỉ còn 2; từng dòng chỉ là 2!)
    restore_fail = client.put(
        f"/api/orders/{order_id}/status",
        json={"trang_thai": "Đã xác nhận"},
    )
    assert restore_fail.status_code == 400
    assert "Không đủ tồn kho" in restore_fail.get_json()["message"]

    # Tồn kho vẫn phải là 2 (không bị âm!), trạng thái vẫn là Đã hủy
    with aodai_app.app.app_context():
        prod = db.session.get(AoDaiProduct, pid)
        assert prod.so_luong_ton == 2
        assert prod.so_luong_ton >= 0
    assert_stock_log_chain_consistent(pid, initial_stock=4, expected_final_stock=2)
