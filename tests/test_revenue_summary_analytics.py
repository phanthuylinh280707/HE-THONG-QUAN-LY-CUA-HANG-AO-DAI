from datetime import datetime
import pytest

import app as aodai_app
from models import Customer, Order, db
from revenue_service import get_revenue_overview_stats


@pytest.fixture
def app_ctx():
    aodai_app.app.config["TESTING"] = True
    aodai_app.app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite://"

    with aodai_app.app.app_context():
        db.drop_all()
        db.create_all()
        cust = Customer(ma_kh="KH_REV_01", ho_ten="Khách Doanh Thu", so_dien_thoai="0901222333")
        db.session.add(cust)
        db.session.commit()
        yield cust
        db.session.remove()
        db.drop_all()


def test_revenue_overview_stats_when_empty(app_ctx):
    stats = get_revenue_overview_stats()
    assert stats["total_revenue"] == 0.0
    assert stats["total_orders"] == 0
    assert stats["completion_rate"] == 0.0
    assert stats["avg_order_value"] == 0.0
    assert stats["best_day"] is None
    assert stats["monthly_growth_percent"] is None


def test_revenue_overview_stats_best_day_and_monthly_growth(app_ctx):
    o1 = Order(
        ma_don_hang="DH_REV_01",
        khach_hang_id=app_ctx.id,
        ngay_dat=datetime(2026, 11, 10, 10, 0),
        tong_tien=1000000.0,
        thanh_toan=1000000.0,
        dia_chi_giao="Huế",
        so_dien_thoai_nhan="0901222333",
        trang_thai="Hoàn thành",
        kenh_ban="Online",
    )
    o2 = Order(
        ma_don_hang="DH_REV_02",
        khach_hang_id=app_ctx.id,
        ngay_dat=datetime(2026, 12, 15, 14, 0),
        tong_tien=1500000.0,
        thanh_toan=1500000.0,
        dia_chi_giao="Tại quầy",
        so_dien_thoai_nhan="0901222333",
        trang_thai="Chờ xác nhận",
        kenh_ban="Tại quầy",
    )
    db.session.add_all([o1, o2])
    db.session.commit()

    stats = get_revenue_overview_stats()
    assert stats["total_revenue"] == 2500000.0
    assert stats["completed_revenue"] == 1000000.0
    assert stats["total_orders"] == 2
    assert stats["completed_orders"] == 1
    assert stats["completion_rate"] == 50.0
    assert stats["avg_order_value"] == 1250000.0
    assert stats["best_day"]["period"] == "2026-12-15"
    assert stats["monthly_growth_percent"] == 50.0
