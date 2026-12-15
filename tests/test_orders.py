import pytest

from app import Order, OrderDetail, Product, User, app, db


@pytest.fixture(scope="module", autouse=True)
def configure_test_db():
    old_uri = app.config.get("SQLALCHEMY_DATABASE_URI")
    old_testing = app.config.get("TESTING")

    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///:memory:"
    app.config["TESTING"] = True
    app.extensions.pop("sqlalchemy", None)
    db.init_app(app)

    yield

    app.config["SQLALCHEMY_DATABASE_URI"] = old_uri
    app.config["TESTING"] = old_testing


@pytest.fixture
def client():
    with app.app_context():
        db.create_all()

        admin = User(
            username="admin_test",
            full_name="Admin Test",
            role="admin",
            is_active_account=True,
        )
        admin.set_password("12345678")

        p1 = Product(name="Ao dai lua do", price=500000, quantity=5)
        p2 = Product(name="Ao dai gam xanh", price=800000, quantity=2)
        p3 = Product(name="Ao dai het hang", price=600000, quantity=0)

        db.session.add_all([admin, p1, p2, p3])
        db.session.commit()

        seed = {"p1_id": p1.id, "p2_id": p2.id, "p3_id": p3.id}
        test_client = app.test_client()

        yield test_client, seed

        db.session.remove()
        db.drop_all()


def login_admin(test_client):
    res = test_client.post(
        "/login",
        json={"username": "admin_test", "password": "12345678"},
    )
    assert res.status_code == 200


def test_admin_orders_page_requires_login_and_renders_modals(client):
    test_client, _ = client

    assert test_client.get("/login-page").status_code == 200

    unauth = test_client.get("/admin/orders-page")
    assert unauth.status_code == 302
    assert "/login-page" in unauth.headers["Location"]

    login_admin(test_client)
    page = test_client.get("/admin/orders-page")
    html = page.get_data(as_text=True)

    assert page.status_code == 200
    assert 'id="posModal"' in html
    assert 'id="orderDetailModal"' in html
    assert 'id="orderSearchInput"' in html


def test_get_order_products_excludes_out_of_stock(client):
    test_client, seed = client
    login_admin(test_client)

    res = test_client.get("/orders/products")
    data = res.get_json()

    assert res.status_code == 200
    assert data["success"] is True
    returned_ids = [p["id"] for p in data["products"]]
    assert seed["p1_id"] in returned_ids
    assert seed["p2_id"] in returned_ids
    assert seed["p3_id"] not in returned_ids


def test_create_pos_order_multiple_products_success(client):
    test_client, seed = client
    login_admin(test_client)

    res = test_client.post(
        "/orders/pos",
        json={
            "customer_name": "Nguyen Van A",
            "customer_phone": "0912345678",
            "discount": 50000,
            "payment_method": "Tiền mặt",
            "items": [
                {"product_id": seed["p1_id"], "quantity": 2},
                {"product_id": seed["p2_id"], "quantity": 1},
            ],
        },
    )
    data = res.get_json()

    assert res.status_code == 201
    assert data["success"] is True
    assert data["order"]["channel"] == "POS"
    assert data["order"]["total_amount"] == 1750000.0
    assert len(data["details"]) == 2

    with app.app_context():
        assert db.session.get(Product, seed["p1_id"]).quantity == 3
        assert db.session.get(Product, seed["p2_id"]).quantity == 1
        assert Order.query.count() == 1
        assert OrderDetail.query.count() == 2


def test_create_pos_order_insufficient_stock_does_not_deduct_any_item(client):
    test_client, seed = client
    login_admin(test_client)

    res = test_client.post(
        "/orders/pos",
        json={
            "customer_name": "Khach Test",
            "items": [
                {"product_id": seed["p1_id"], "quantity": 2},
                {"product_id": seed["p2_id"], "quantity": 10},
            ],
        },
    )
    data = res.get_json()

    assert res.status_code == 400
    assert data["success"] is False

    with app.app_context():
        assert db.session.get(Product, seed["p1_id"]).quantity == 5
        assert db.session.get(Product, seed["p2_id"]).quantity == 2
        assert Order.query.count() == 0


def test_create_pos_order_validation_errors(client):
    test_client, seed = client
    login_admin(test_client)

    res_empty = test_client.post("/orders/pos", json={"items": []})
    assert res_empty.status_code == 400

    res_dup = test_client.post(
        "/orders/pos",
        json={
            "items": [
                {"product_id": seed["p1_id"], "quantity": 1},
                {"product_id": seed["p1_id"], "quantity": 1},
            ]
        },
    )
    assert res_dup.status_code == 400

    res_neg_discount = test_client.post(
        "/orders/pos",
        json={
            "discount": -1000,
            "items": [{"product_id": seed["p1_id"], "quantity": 1}],
        },
    )
    assert res_neg_discount.status_code == 400

    res_over_discount = test_client.post(
        "/orders/pos",
        json={
            "discount": 9999999,
            "items": [{"product_id": seed["p1_id"], "quantity": 1}],
        },
    )
    assert res_over_discount.status_code == 400


def test_search_orders_by_code_name_and_phone(client):
    test_client, seed = client
    login_admin(test_client)

    r1 = test_client.post(
        "/orders/pos",
        json={
            "customer_name": "Tran Thi B",
            "customer_phone": "0988111222",
            "items": [{"product_id": seed["p1_id"], "quantity": 1}],
        },
    ).get_json()

    r2 = test_client.post(
        "/orders/pos",
        json={
            "customer_name": "Le Van C",
            "customer_phone": "0977333444",
            "items": [{"product_id": seed["p2_id"], "quantity": 1}],
        },
    ).get_json()

    code1 = r1["order"]["order_code"]
    code2 = r2["order"]["order_code"]

    by_code = test_client.get(f"/admin/orders?keyword={code1}").get_json()
    assert by_code["total"] == 1
    assert by_code["orders"][0]["order_code"] == code1

    by_name = test_client.get("/admin/orders?keyword=Le Van").get_json()
    assert by_name["total"] == 1
    assert by_name["orders"][0]["order_code"] == code2

    by_phone = test_client.get("/admin/orders?keyword=0988111").get_json()
    assert by_phone["total"] == 1
    assert by_phone["orders"][0]["order_code"] == code1


def test_get_order_detail_by_id_code_and_not_found(client):
    test_client, seed = client
    login_admin(test_client)

    created = test_client.post(
        "/orders/pos",
        json={
            "customer_name": "Pham Minh D",
            "customer_phone": "0909000111",
            "items": [
                {"product_id": seed["p1_id"], "quantity": 1},
                {"product_id": seed["p2_id"], "quantity": 1},
            ],
        },
    ).get_json()

    oid = created["order"]["id"]
    code = created["order"]["order_code"]

    by_id = test_client.get(f"/admin/orders/{oid}")
    assert by_id.status_code == 200
    assert len(by_id.get_json()["details"]) == 2

    by_code = test_client.get(f"/admin/orders/{code}")
    assert by_code.status_code == 200
    assert by_code.get_json()["order"]["id"] == oid

    not_found = test_client.get("/admin/orders/999999")
    assert not_found.status_code == 404
