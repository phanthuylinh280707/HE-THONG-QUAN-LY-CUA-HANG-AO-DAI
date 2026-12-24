import os
from datetime import datetime, timedelta, timezone

import pytest

os.environ["DATABASE_URL"] = "sqlite://"

import app as aodai_app
from models import AoDaiProduct, Customer, Order, OrderItem, RevenueSummary, db
from revenue_service import sync_revenue_summaries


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


def _login_admin(client):
    res = client.post("/api/auth/login", json={"username": "admin", "password": "Admin@123"})
    assert res.status_code == 200


def test_checkout_immediately_persists_order_and_daily_monthly_revenue(client):
    _login_admin(client)
    before_day = client.get("/api/reports/revenue?group_by=day").get_json()["total_revenue"]
    before_month = client.get("/api/reports/revenue?group_by=month").get_json()["total_revenue"]

    prods = client.get("/api/store/products").get_json()["products"]
    p1 = prods[0]

    buy_res = client.post(
        "/api/store/checkout",
        json={
            "ho_ten": "Khách Lưu Đơn",
            "so_dien_thoai": "0908123456",
            "dia_chi_giao": "100 Lê Lợi, Huế",
            "phuong_thuc_tt": "Thanh toán khi nhận hàng (COD)",
            "items": [{"product_id": p1["id"], "so_luong": 2}],
        },
    )
    assert buy_res.status_code == 201
    order = buy_res.get_json()["order"]
    order_total = order["thanh_toan"]

    # Đơn hàng phải tồn tại trong danh sách đơn & tra cứu
    lookup = client.get(f"/api/store/orders/lookup?q={order['ma_don_hang']}").get_json()["orders"]
    assert len(lookup) == 1
    assert lookup[0]["ma_don_hang"] == order["ma_don_hang"]

    # Doanh thu theo ngày & theo tháng lập tức tăng đúng bằng tổng thanh toán đơn mới
    after_day = client.get("/api/reports/revenue?group_by=day").get_json()
    after_month = client.get("/api/reports/revenue?group_by=month").get_json()
    assert after_day["total_revenue"] == round(before_day + order_total, 2)
    assert after_month["total_revenue"] == round(before_month + order_total, 2)

    # Kiểm tra bảng tong_hop_doanh_thu đã lưu bản ghi day & month
    today_day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    today_month = datetime.now(timezone.utc).strftime("%Y-%m")
    with aodai_app.app.app_context():
        day_row = RevenueSummary.query.filter_by(period_type="day", period_key=today_day).first()
        month_row = RevenueSummary.query.filter_by(period_type="month", period_key=today_month).first()
        assert day_row is not None and day_row.total_revenue >= order_total
        assert month_row is not None and month_row.total_revenue >= order_total

    # Hủy đơn -> doanh thu ngày & tháng tự giảm lại chính xác
    cancel = client.put(f"/api/orders/{order['id']}/status", json={"trang_thai": "Đã hủy"})
    assert cancel.status_code == 200
    after_cancel = client.get("/api/reports/revenue?group_by=day").get_json()["total_revenue"]
    assert after_cancel == round(before_day, 2)


def test_historical_orders_and_previous_month_revenue_never_disappear(client):
    _login_admin(client)
    old_dt = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=45)
    old_day_key = old_dt.strftime("%Y-%m-%d")
    old_month_key = old_dt.strftime("%Y-%m")

    with aodai_app.app.app_context():
        kh = Customer.query.first()
        prod = AoDaiProduct.query.first()
        old_order = Order(
            ma_don_hang="DHOLD001",
            khach_hang_id=kh.id,
            tong_tien=2000000.0,
            giam_gia=0.0,
            phi_ship=0.0,
            thanh_toan=2000000.0,
            phuong_thuc_tt="Chuyển khoản ngân hàng",
            kenh_ban="Online",
            dia_chi_giao="TP. Huế",
            so_dien_thoai_nhan="0912345678",
            trang_thai="Hoàn thành",
            ngay_dat=old_dt,
        )
        db.session.add(old_order)
        db.session.flush()
        db.session.add(
            OrderItem(
                order_id=old_order.id,
                product_id=prod.id,
                ma_sp=prod.ma_sp,
                ten_sp=prod.ten_sp,
                kich_co=prod.kich_co,
                mau_sac=prod.mau_sac,
                so_luong=1,
                don_gia=2000000.0,
                thanh_tien=2000000.0,
            )
        )
        sync_revenue_summaries(commit=True)

    # Đơn hàng 45 ngày trước vẫn còn nguyên trong danh sách đơn & sổ doanh thu ngày/tháng
    orders = client.get("/api/orders").get_json()["orders"]
    assert any(o["ma_don_hang"] == "DHOLD001" for o in orders)

    day_rows = client.get("/api/reports/revenue?group_by=day").get_json()["data"]
    month_rows = client.get("/api/reports/revenue?group_by=month").get_json()["data"]
    assert any(r["period"] == old_day_key and r["revenue"] == 2000000.0 for r in day_rows)
    assert any(r["period"] == old_month_key and r["revenue"] >= 2000000.0 for r in month_rows)

    # Kênh bán & Top 5 đều có dữ liệu hợp lệ (không rỗng)
    ch = client.get("/api/reports/channels").get_json()["data"]
    assert sum(c["revenue"] for c in ch) >= 2000000.0
    top = client.get("/api/reports/top-products").get_json()["data"]
    assert len(top) >= 1


def test_sqlite_uri_resolver_keeps_consistent_instance_path():
    assert aodai_app._resolve_sqlite_uri("sqlite://") == "sqlite://"
    resolved = aodai_app._resolve_sqlite_uri("sqlite:///quan_ly_cua_hang_ao_dai_v2.db")
    assert resolved.startswith("sqlite:///")
    assert "/instance/quan_ly_cua_hang_ao_dai_v2.db" in resolved

def test_safe_revenue_amount_edge_cases():
    from revenue_service import _safe_revenue_amount
    assert _safe_revenue_amount(None) == 0.0
    assert _safe_revenue_amount(True) == 0.0
    assert _safe_revenue_amount(-500) == 0.0
    assert _safe_revenue_amount("125000.5") == 125000.5
def test_safe_revenue_amount_invalid_inputs():
    from revenue_service import _safe_revenue_amount
    assert _safe_revenue_amount("abc") == 0.0
    assert _safe_revenue_amount(float("nan")) == 0.0
    assert _safe_revenue_amount(float("inf")) == 0.0
    assert _safe_revenue_amount(float("-inf")) == 0.0