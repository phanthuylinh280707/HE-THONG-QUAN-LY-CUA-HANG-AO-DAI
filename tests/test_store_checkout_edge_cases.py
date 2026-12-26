import math
import pytest

import app as aodai_app
from models import db
from routes.store import (
    FREE_GIFT_QTY_THRESHOLD,
    FREE_SHIPPING_THRESHOLD,
    MAX_VAT_RATE,
    calculate_free_ship_progress,
    calculate_vat_amount,
    sanitize_vat_rate,
)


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


def test_sanitize_vat_rate_and_calculate_vat_edge_cases():
    assert sanitize_vat_rate(None) == 0.0
    assert sanitize_vat_rate(True) == 0.0
    assert sanitize_vat_rate(-5) == 0.0
    assert sanitize_vat_rate("abc") == 0.0
    assert sanitize_vat_rate(math.nan) == 0.0
    assert sanitize_vat_rate(math.inf) == 0.0
    assert sanitize_vat_rate(8) == 8.0
    assert sanitize_vat_rate(99) == MAX_VAT_RATE

    assert calculate_vat_amount(-100000, 8) == 0.0
    assert calculate_vat_amount(1000000, -8) == 0.0
    assert calculate_vat_amount(1000000, 8) == 80000.0
    assert calculate_vat_amount(1000000, 50) == 200000.0


def test_calculate_free_ship_progress_boundaries():
    empty = calculate_free_ship_progress(0)
    assert empty["free_ship_remaining"] == FREE_SHIPPING_THRESHOLD
    assert empty["free_ship_progress_percent"] == 0

    half = calculate_free_ship_progress(FREE_SHIPPING_THRESHOLD / 2)
    assert half["free_ship_remaining"] == FREE_SHIPPING_THRESHOLD / 2
    assert half["free_ship_progress_percent"] == 50

    full = calculate_free_ship_progress(FREE_SHIPPING_THRESHOLD + 500000)
    assert full["free_ship_remaining"] == 0.0
    assert full["free_ship_progress_percent"] == 100


def test_cart_sync_returns_free_ship_and_gift_box_progress(client):
    products = client.get("/api/store/products").get_json()["products"]
    p1 = products[0]

    res = client.post(
        "/api/store/cart/sync",
        json={"items": [{"product_id": p1["id"], "kich_co": "M", "so_luong": 2, "gia_ban": p1["gia_ban"]}]},
    )
    assert res.status_code == 200
    data = res.get_json()
    assert data["success"] is True
    assert data["free_ship_progress_percent"] >= 0
    assert data["free_ship_remaining"] >= 0
    assert data["gift_box_remaining_qty"] == max(0, FREE_GIFT_QTY_THRESHOLD - 2)
    assert data["qualifies_free_gift"] is False
