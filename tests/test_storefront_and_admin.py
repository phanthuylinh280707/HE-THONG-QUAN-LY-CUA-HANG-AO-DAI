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
    assert login.get_json().get("user", {}).get("username") == "staff"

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


def test_admin_products_filter_stock_and_sort(client):
    login = client.post("/api/auth/login", json={"username": "admin", "password": "Admin@123"})
    assert login.status_code == 200

    # Tao 1 san pham het hang (ton = 0) de test day du cac nhom ton kho
    res_out = client.post(
        "/api/products",
        json={
            "ma_sp": "AD098",
            "ten_sp": "Áo Dài Hết Hàng Test",
            "gia_ban": 500000,
            "so_luong_ton": 0,
            "nguong_toi_thieu": 5,
        },
    )
    assert res_out.status_code == 201

    all_res = client.get("/api/products").get_json()
    assert all_res["success"] is True
    summary = all_res["summary"]
    assert summary["out_of_stock"] >= 1
    assert summary["low_stock"] >= 1
    assert summary["in_stock"] >= 1
    assert summary["low_or_out"] == summary["low_stock"] + summary["out_of_stock"]

    # Loc het hang
    out_items = client.get("/api/products?stock_status=out_of_stock").get_json()["products"]
    assert len(out_items) == summary["out_of_stock"]
    assert all(p["so_luong_ton"] <= 0 for p in out_items)

    # Loc sap het hang
    low_items = client.get("/api/products?stock_status=low_stock").get_json()["products"]
    assert len(low_items) == summary["low_stock"]
    assert all(0 < p["so_luong_ton"] <= p["nguong_toi_thieu"] for p in low_items)

    # Loc sap het hoac het hang
    low_or_out_items = client.get("/api/products?stock_status=low_or_out").get_json()["products"]
    assert len(low_or_out_items) == summary["low_or_out"]
    assert all(p["so_luong_ton"] <= p["nguong_toi_thieu"] for p in low_or_out_items)

    # Loc con hang on dinh
    in_items = client.get("/api/products?stock_status=in_stock").get_json()["products"]
    assert len(in_items) == summary["in_stock"]
    assert all(p["so_luong_ton"] > p["nguong_toi_thieu"] for p in in_items)

    # Sap xep theo gia tang / giam
    price_asc = client.get("/api/products?sort=price_asc").get_json()["products"]
    prices_asc = [p["gia_ban"] for p in price_asc]
    assert prices_asc == sorted(prices_asc)

    price_desc = client.get("/api/products?sort=price_desc").get_json()["products"]
    prices_desc = [p["gia_ban"] for p in price_desc]
    assert prices_desc == sorted(prices_desc, reverse=True)

    # Sap xep theo ton kho tang / giam
    stock_asc = client.get("/api/products?sort=stock_asc").get_json()["products"]
    stocks_asc = [p["so_luong_ton"] for p in stock_asc]
    assert stocks_asc == sorted(stocks_asc)

    stock_desc = client.get("/api/products?sort=stock_desc").get_json()["products"]
    stocks_desc = [p["so_luong_ton"] for p in stock_desc]
    assert stocks_desc == sorted(stocks_desc, reverse=True)


def test_product_image_upload_and_permissions(client, tmp_path):
    import io
    from pathlib import Path

    # Nhan vien khong co quyen upload anh
    client.post("/api/auth/login", json={"username": "staff", "password": "Staff@123"})
    forbidden = client.post(
        "/api/products/upload-image",
        data={"image": (io.BytesIO(b"<svg></svg>"), "test.svg")},
        content_type="multipart/form-data",
    )
    assert forbidden.status_code == 403

    # Dang nhap admin
    client.post("/api/auth/login", json={"username": "admin", "password": "Admin@123"})

    # Tu choi dinh dang khong hop le
    bad_ext = client.post(
        "/api/products/upload-image",
        data={"image": (io.BytesIO(b"hello"), "malware.exe")},
        content_type="multipart/form-data",
    )
    assert bad_ext.status_code == 400

    # Upload anh hop le va gan cho san pham
    uploaded_paths = []
    try:
        up_res = client.post(
            "/api/products/upload-image",
            data={"ma_sp": "AD097", "image": (io.BytesIO(b"\x89PNG\r\n\x1a\nfake"), "ad097.png")},
            content_type="multipart/form-data",
        )
        assert up_res.status_code == 201
        image_url = up_res.get_json()["image_url"]
        assert image_url.startswith("/static/images/aodai/ad097_")
        assert image_url.endswith(".png")
        uploaded_paths.append(Path(aodai_app.app.root_path) / image_url.lstrip("/"))
        assert uploaded_paths[-1].is_file()

        # Upload truc tiep len san pham da co (mo phong nap anh tu thu muc)
        p1 = client.get("/api/products").get_json()["products"][0]
        set_res = client.post(
            f"/api/products/{p1['id']}/image",
            data={"image": (io.BytesIO(b"<svg xmlns='http://www.w3.org/2000/svg'></svg>"), "AD001.svg")},
            content_type="multipart/form-data",
        )
        assert set_res.status_code == 200
        assigned_url = set_res.get_json()["image_url"]
        assert assigned_url.startswith("/static/images/aodai/")
        assert set_res.get_json()["product"]["image_url"] == assigned_url
        uploaded_paths.append(Path(aodai_app.app.root_path) / assigned_url.lstrip("/"))
        assert uploaded_paths[-1].is_file()

        # Kiem tra HTML co cac thanh phan UI moi
        home = client.get("/")
        assert home.status_code == 200
        assert b"adminProdStockFilter" in home.data
        assert b"adminProdSort" in home.data
        assert b"folderImageModal" in home.data
        assert b"pmImageFile" in home.data
    finally:
        for p in uploaded_paths:
            if p.is_file():
                p.unlink()


def test_day4_storefront_ui_elements(client):
    home = client.get("/")
    assert home.status_code == 200
    assert b"heroSlider" in home.data
    assert b"heroSlidesTrack" in home.data
    assert b"heroSliderDots" in home.data
    assert b"recentlyViewedSection" in home.data
    assert b"recentlyViewedGrid" in home.data
    assert b"scrollToTopBtn" in home.data
    assert b"voucherStrip" in home.data

    css_res = client.get("/static/css/style.css")
    assert css_res.status_code == 200
    assert b".hero-slider" in css_res.data
    assert b".scroll-top-btn" in css_res.data
    assert b"skeletonShimmer" in css_res.data

    js_res = client.get("/static/js/app.js")
    assert js_res.status_code == 200
    assert b"initHeroSlider" in js_res.data
    assert b"renderStoreSkeleton" in js_res.data
    assert b"recordRecentlyViewed" in js_res.data
    assert b"initScrollToTop" in js_res.data


def test_day5_responsive_contrast_and_empty_state_assets(client):
    css_res = client.get("/static/css/style.css")
    assert css_res.status_code == 200
    assert b"--primary" in css_res.data
    assert b"--gold-text" in css_res.data
    assert b".empty-state-card" in css_res.data
    assert b":focus-visible" in css_res.data
    assert b"@media (max-width: 768px)" in css_res.data
    assert b"@media (max-width: 480px)" in css_res.data

    js_res = client.get("/static/js/app.js")
    assert js_res.status_code == 200
    assert b"renderEmptyState" in js_res.data
    assert b"resetStoreFilters" in js_res.data
    assert b"empty-state-card" in js_res.data


def test_cross_browser_layout_table_modal_fixes(client):
    home = client.get("/")
    assert home.status_code == 200
    assert b'class="track-form"' in home.data
    assert b'class="dashboard-charts-grid"' in home.data
    assert b'class="field grid-span-2"' in home.data

    css_res = client.get("/static/css/style.css")
    assert css_res.status_code == 200
    assert b".track-form" in css_res.data
    assert b".dashboard-charts-grid" in css_res.data
    assert b".admin-order-meta-grid" in css_res.data
    assert b"minmax(0, 1fr)" in css_res.data
    assert b"-webkit-backdrop-filter" in css_res.data
    assert b"overflow-wrap: anywhere" in css_res.data

    js_res = client.get("/static/js/app.js")
    assert js_res.status_code == 200
    assert b"kich_co: i.kich_co" in js_res.data
    assert b"admin-order-meta-grid" in js_res.data


def test_restored_admin_dashboard_add_aodai_and_customer_ui(client):
    home = client.get("/")
    assert home.status_code == 200
    html = home.get_data(as_text=True)
    for expected_id in (
        'id="heroSlider"',
        'id="recentlyViewedSection"',
        'id="scrollToTopBtn"',
        'id="adminRoleScope"',
        'id="tabAddAoDaiBtn"',
        'id="revenueDashboardSection"',
        'id="staffDashboardSection"',
        'id="btnChartGroupDay"',
        'id="btnChartGroupMonth"',
        'id="revenueHistoryTableBody"',
        'id="admin-tab-add-aodai"',
        'id="adminAddAoDaiForm"',
        'id="adminImagesGrid"',
        'id="customerSearch"',
        'id="customerTierFilter"',
    ):
        assert expected_id in html

    js_text = client.get("/static/js/app.js").get_data(as_text=True).replace("\r\n", "\n")
    assert "async function generateMissingAoDaiImages() {" in js_text
    idx = js_text.index("async function generateMissingAoDaiImages()")
    snippet = js_text[idx:idx + 500]
    assert 'showToast(err.message, "error");\n  }\n}' in snippet


def test_customers_api_merged_filter_and_validation(client):
    login = client.post("/api/auth/login", json={"username": "admin", "password": "Admin@123"})
    assert login.status_code == 200

    empty_name = client.post("/api/customers", json={"ho_ten": "   ", "so_dien_thoai": "0901000111"})
    assert empty_name.status_code == 400

    created = client.post(
        "/api/customers",
        json={
            "ho_ten": "Phạm Bảo Châu",
            "so_dien_thoai": "0901000111",
            "email": "chau@example.com",
            "dia_chi": "Huế",
        },
    )
    assert created.status_code == 201
    cust = created.get_json()["customer"]
    assert cust["ho_ten"] == "Phạm Bảo Châu"

    dup_phone = client.post(
        "/api/customers",
        json={"ho_ten": "Người Trùng Số", "so_dien_thoai": "0901000111"},
    )
    assert dup_phone.status_code == 409

    search_res = client.get("/api/customers?q=0901000111&hang=Th%C6%B0%E1%BB%9Dng")
    assert search_res.status_code == 200
    found = search_res.get_json()["customers"]
    assert len(found) == 1
    assert found[0]["id"] == cust["id"]

    vip_res = client.get("/api/customers?hang=VIP")
    assert vip_res.status_code == 200
    assert all(c["hang_khach_hang"] == "VIP" for c in vip_res.get_json()["customers"])


def test_no_duplicate_flask_routes_and_clean_security_panel():
    seen = {}
    dups = []
    for rule in aodai_app.app.url_map.iter_rules():
        for method in sorted(m for m in rule.methods if m not in ("HEAD", "OPTIONS")):
            key = (rule.rule, method)
            if key in seen:
                dups.append((key, seen[key], rule.endpoint))
            seen[key] = rule.endpoint
    assert dups == []


def test_appointment_booking_sqlite_flow_and_ui(client):
    from datetime import date, timedelta

    home = client.get("/")
    assert home.status_code == 200
    html = home.get_data(as_text=True)
    assert 'id="publicAppointmentSection"' in html
    assert 'id="publicAppointmentForm"' in html
    assert 'class="modal fade"' not in html
    assert html.count('id="pendingOrdersBadge"') == 1
    assert html.index('id="adminAppBox"') < html.index('id="account-security-toolbar"')

    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    pub_res = client.post(
        "/api/public/appointments",
        json={
            "ho_ten": "Trần Khánh Trúc",
            "so_dien_thoai": "0912345999",
            "email": "truc@example.com",
            "ngay_thu_do": tomorrow,
            "khung_gio": "08:00 - 10:00",
            "ghi_chu": "Thử áo dài lụa tím",
        },
    )
    assert pub_res.status_code == 201
    appt = pub_res.get_json()["appointment"]

    client.post("/api/auth/login", json={"username": "admin", "password": "Admin@123"})
    list_res = client.get("/api/appointments")
    assert list_res.status_code == 200
    codes = [a["ma_lich_hen"] for a in list_res.get_json()["appointments"]]
    assert appt["ma_lich_hen"] in codes

    upd = client.put(
        f"/api/appointments/{appt['ma_lich_hen']}/status",
        json={"trang_thai": "Đã thử"},
    )
    assert upd.status_code == 200


def test_image_json_assignment_and_security_endpoints(client):
    unauth_gen = client.post("/api/products/images/generate-illustrations", json={})
    assert unauth_gen.status_code == 401

    login = client.post("/api/auth/login", json={"username": "admin", "password": "Admin@123"})
    assert login.status_code == 200

    p1 = client.get("/api/products").get_json()["products"][0]
    url_res = client.post(
        f"/api/products/{p1['id']}/image",
        json={"image_url": "https://example.com/aodai-new.jpg"},
    )
    assert url_res.status_code == 200
    assert url_res.get_json()["image_url"] == "https://example.com/aodai-new.jpg"

    sec_status = client.get("/api/security/status")
    assert sec_status.status_code == 200
    assert sec_status.get_json()["authenticated"] is True

    sec_accounts = client.get("/api/security/accounts")
    assert sec_accounts.status_code == 200
    assert len(sec_accounts.get_json()["accounts"]) >= 3


def test_hero_banners_crud_upload_and_ui(client):
    import io
    from pathlib import Path

    home = client.get("/")
    assert home.status_code == 200
    html = home.get_data(as_text=True)
    for expected in (
        "/static/images/banners/hero_tet.jpg",
        "/static/images/banners/hero_wedding.jpg",
        "/static/images/banners/hero_heritage.jpg",
        "hero-slide-scrim",
        "btn-hero-secondary",
        'id="tabBannersBtn"',
        'id="admin-tab-banners"',
        'id="bannerSlideForm"',
        'id="bnLivePreview"',
    ):
        assert expected in html

    # Khách xem được 3 cảnh banner mặc định có ảnh độ phân giải cao
    pub = client.get("/api/store/banners")
    assert pub.status_code == 200
    pub_data = pub.get_json()["banners"]
    assert len(pub_data) == 3
    assert all(b["image_url"].startswith("/static/images/banners/hero_") for b in pub_data)

    # Nhân viên (employee) không được sửa/thêm banner
    client.post("/api/auth/login", json={"username": "staff", "password": "Staff@123"})
    forbidden = client.post("/api/banners", json={"title": "Cảnh bị chặn"})
    assert forbidden.status_code == 403

    # Admin đăng nhập: upload ảnh banner mới, thêm cảnh mới, cập nhật và xóa sạch
    client.post("/api/auth/login", json={"username": "admin", "password": "Admin@123"})
    uploaded_files = []
    try:
        up = client.post(
            "/api/banners/upload-image",
            data={"image": (io.BytesIO(b"\xff\xd8\xff\xe0fakejpeg"), "custom_banner.jpg")},
            content_type="multipart/form-data",
        )
        assert up.status_code == 201
        img_url = up.get_json()["image_url"]
        assert img_url.startswith("/static/images/banners/custom_")
        uploaded_files.append(Path(aodai_app.app.root_path) / img_url.lstrip("/"))
        assert uploaded_files[-1].is_file()

        created = client.post(
            "/api/banners",
            json={
                "badge": "🪷 Bộ Sưu Tập Dạ Hội",
                "title": "Áo Dài Lụa Đính Kết Thủ Công",
                "description": "Thiết kế sang trọng cho tiệc tối và sự kiện đặc biệt.",
                "cta_label": "Xem BST Dạ Hội →",
                "cta_category": "Áo dài dạ hội",
                "theme": "theme-heritage",
                "image_url": img_url,
                "sort_order": 4,
                "is_active": True,
            },
        )
        assert created.status_code == 201
        new_slide = created.get_json()["banner"]
        assert new_slide["title"] == "Áo Dài Lụa Đính Kết Thủ Công"

        pub_after = client.get("/api/store/banners").get_json()["banners"]
        assert len(pub_after) == 4

        upd = client.put(
            f"/api/banners/{new_slide['id']}",
            json={"title": "Áo Dài Dạ Hội Hoàng Gia", "is_active": False},
        )
        assert upd.status_code == 200
        assert upd.get_json()["banner"]["title"] == "Áo Dài Dạ Hội Hoàng Gia"
        assert len(client.get("/api/store/banners").get_json()["banners"]) == 3

        deleted = client.delete(f"/api/banners/{new_slide['id']}")
        assert deleted.status_code == 200
    finally:
        for p in uploaded_files:
            if p.is_file():
                p.unlink()


def test_product_card_lookbook_3_4_and_quick_actions(client):
    css_text = client.get("/static/css/style.css").get_data(as_text=True)
    for snippet in (
        "aspect-ratio: 3 / 4",
        "object-fit: cover",
        "transform: scale(1.06)",
        ".tag-bestseller",
        ".product-visual-quickbar",
        ".card-quick-btn",
    ):
        assert snippet in css_text

    js_text = client.get("/static/js/app.js").get_data(as_text=True)
    for snippet in (
        "tag-bestseller",
        "🔥 Bán chạy",
        "wishlist-btn",
        "product-visual-quickbar",
        "Xem chi tiết",
        "Thêm nhanh",
    ):
        assert snippet in js_text


def test_detail_modal_gallery_zoom_5meas_custom_and_sp_share(client):
    css_text = client.get("/static/css/style.css").get_data(as_text=True)
    for snippet in (
        ".detail-gallery-col",
        ".detail-zoom-btn",
        ".detail-gallery-thumbs",
        ".custom-measure-box",
        ".share-link-bar",
        ".review-summary-box",
    ):
        assert snippet in css_text

    js_text = client.get("/static/js/app.js").get_data(as_text=True)
    for snippet in (
        "selectDetailGallerySlide",
        "toggleDetailZoom",
        "mHip",
        "Vòng mông",
        "customMeasureBox",
        "STAR_LABELS",
        "formatCustomMeasureSummary",
        "?sp=",
        'params.get("sp")',
    ):
        assert snippet in js_text

    products_res = client.get("/api/store/products")
    assert products_res.status_code == 200
    product = products_res.get_json()["products"][0]

    checkout_res = client.post(
        "/api/store/checkout",
        json={
            "ho_ten": "Khách May Đo Test",
            "so_dien_thoai": "0912345678",
            "dia_chi_giao": "123 Lê Lợi, Huế",
            "phuong_thuc_tt": "Thanh toán khi nhận hàng (COD)",
            "ghi_chu": "Số đo riêng (AD001): Cao 160cm · Nặng 49kg · Ngực 84cm · Eo 65cm · Mông 90cm",
            "items": [
                {
                    "product_id": product["id"],
                    "so_luong": 1,
                    "kich_co": "May đo",
                }
            ],
        },
    )
    assert checkout_res.status_code == 201
    order_data = checkout_res.get_json()["order"]
    assert "Số đo riêng" in (order_data.get("ghi_chu") or "")
    assert order_data["items"][0]["kich_co"] in ("MAY ĐO", "May đo")


def test_folder_image_modal_progress_mapping_and_error_details(client):
    import io
    from pathlib import Path

    html = client.get("/").get_data(as_text=True)
    for elem_id in (
        'id="folderImageModal"',
        'id="folderUploadProgressWrap"',
        'id="folderUploadProgressText"',
        'id="folderUploadProgressPercent"',
        'id="folderUploadProgressBar"',
        'id="folderUploadProgressStats"',
        'id="folderUploadErrorBox"',
        'id="folderUploadErrorList"',
        'id="btnRetryFailedFolderImages"',
        'id="folderImageInput"',
        'id="multiImageInput"',
    ):
        assert elem_id in html

    css_text = client.get("/static/css/style.css").get_data(as_text=True)
    for cls_name in (
        ".folder-progress-wrap",
        ".folder-progress-fill",
        ".folder-error-box",
        ".folder-row-error",
        ".folder-row-done",
        ".folder-row-detail",
    ):
        assert cls_name in css_text

    js_text = client.get("/static/js/app.js").get_data(as_text=True)
    for fn_name in (
        "matchProductForImageFilename",
        "uploadSingleProductImageWithProgress",
        "updateFolderUploadProgressUI",
        "renderFolderUploadErrorSummary",
        "retryFailedFolderImages",
        "syncFolderDuplicateWarnings",
    ):
        assert fn_name in js_text

    client.post("/api/auth/login", json={"username": "admin", "password": "Admin@123"})
    products = client.get("/api/products").get_json()["products"]
    p1 = products[0]

    uploaded_paths = []
    try:
        # 1. File hợp lệ map theo tên AD001.jpg
        ok_res = client.post(
            f"/api/products/{p1['id']}/image",
            data={"image": (io.BytesIO(b"\xff\xd8\xff\xe0fakejpg"), f"{p1['ma_sp']}.jpg")},
            content_type="multipart/form-data",
        )
        assert ok_res.status_code == 200
        ok_json = ok_res.get_json()
        assert ok_json["success"] is True
        assert p1["ma_sp"] in ok_json["message"]
        uploaded_paths.append(Path(aodai_app.app.root_path) / ok_json["image_url"].lstrip("/"))
        assert uploaded_paths[-1].is_file()

        # 2. File rỗng -> trả lỗi chi tiết
        empty_res = client.post(
            f"/api/products/{p1['id']}/image",
            data={"image": (io.BytesIO(b""), "AD001_empty.jpg")},
            content_type="multipart/form-data",
        )
        assert empty_res.status_code == 400
        assert "rỗng" in empty_res.get_json()["message"]

        # 3. Định dạng không hỗ trợ -> trả lỗi chi tiết
        bad_ext = client.post(
            f"/api/products/{p1['id']}/image",
            data={"image": (io.BytesIO(b"BMPdata"), "AD001.bmp")},
            content_type="multipart/form-data",
        )
        assert bad_ext.status_code == 400
        assert "Chỉ hỗ trợ ảnh" in bad_ext.get_json()["message"]

        # 4. Vượt dung lượng > 2MB -> trả lỗi chi tiết
        oversize = client.post(
            f"/api/products/{p1['id']}/image",
            data={"image": (io.BytesIO(b"0" * (2 * 1024 * 1024 + 10)), "AD001_big.jpg")},
            content_type="multipart/form-data",
        )
        assert oversize.status_code == 400
        assert "2MB" in oversize.get_json()["message"]

        # 5. Sản phẩm không tồn tại -> 404
        missing = client.post(
            "/api/products/999999/image",
            data={"image": (io.BytesIO(b"\xff\xd8\xff\xe0fakejpg"), "AD999.jpg")},
            content_type="multipart/form-data",
        )
        assert missing.status_code == 404
        assert "Không tìm thấy sản phẩm" in missing.get_json()["message"]
    finally:
        for p in uploaded_paths:
            if p.is_file():
                p.unlink()
def test_auto_venv_and_postgres_driver_selection(monkeypatch):
    # Đảm bảo helper _ensure_project_venv không re-exec khi import trong pytest
    assert hasattr(aodai_app, "_ensure_project_venv")
    aodai_app._ensure_project_venv()

    # Trường hợp chỉ có psycopg2 (không có psycopg) trên SQLAlchemy 2.1 -> phải dùng postgresql+psycopg2://
    monkeypatch.setattr(
        aodai_app.importlib.util,
        "find_spec",
        lambda name: object() if name == "psycopg2" else None,
    )
    assert aodai_app._sanitize_database_url("postgresql://user:pw@host:5432/db").startswith(
        "postgresql+psycopg2://"
    )

    # Trường hợp chỉ có psycopg (không có psycopg2) -> phải dùng postgresql+psycopg://
    monkeypatch.setattr(
        aodai_app.importlib.util,
        "find_spec",
        lambda name: object() if name == "psycopg" else None,
    )
    assert aodai_app._sanitize_database_url("postgres://user:pw@host:5432/db?channel_binding=require").startswith(
        "postgresql+psycopg://"
    )
    assert "channel_binding" not in aodai_app._sanitize_database_url(
        "postgres://user:pw@host:5432/db?sslmode=require&channel_binding=require"
    )


def test_folder_image_modal_progress_mapping_and_error_details(client):
    import io
    from pathlib import Path

    html = client.get("/").get_data(as_text=True)
    for elem_id in (
        'id="folderImageModal"',
        'id="folderUploadProgressWrap"',
        'id="folderUploadProgressText"',
        'id="folderUploadProgressPercent"',
        'id="folderUploadProgressBar"',
        'id="folderUploadProgressStats"',
        'id="folderUploadErrorBox"',
        'id="folderUploadErrorList"',
        'id="btnRetryFailedFolderImages"',
        'id="folderImageInput"',
        'id="multiImageInput"',
    ):
        assert elem_id in html

    css_text = client.get("/static/css/style.css").get_data(as_text=True)
    for cls_name in (
        ".folder-progress-wrap",
        ".folder-progress-fill",
        ".folder-error-box",
        ".folder-row-error",
        ".folder-row-done",
        ".folder-row-detail",
    ):
        assert cls_name in css_text

    js_text = client.get("/static/js/app.js").get_data(as_text=True)
    for fn_name in (
        "matchProductForImageFilename",
        "uploadSingleProductImageWithProgress",
        "updateFolderUploadProgressUI",
        "renderFolderUploadErrorSummary",
        "retryFailedFolderImages",
        "syncFolderDuplicateWarnings",
    ):
        assert fn_name in js_text

    client.post("/api/auth/login", json={"username": "admin", "password": "Admin@123"})
    products = client.get("/api/products").get_json()["products"]
    p1 = products[0]

    uploaded_paths = []
    try:
        # 1. File hợp lệ map theo tên AD001.jpg
        ok_res = client.post(
            f"/api/products/{p1['id']}/image",
            data={"image": (io.BytesIO(b"\xff\xd8\xff\xe0fakejpg"), f"{p1['ma_sp']}.jpg")},
            content_type="multipart/form-data",
        )
        assert ok_res.status_code == 200
        ok_json = ok_res.get_json()
        assert ok_json["success"] is True
        assert p1["ma_sp"] in ok_json["message"]
        uploaded_paths.append(Path(aodai_app.app.root_path) / ok_json["image_url"].lstrip("/"))
        assert uploaded_paths[-1].is_file()

        # 2. File rỗng -> trả lỗi chi tiết
        empty_res = client.post(
            f"/api/products/{p1['id']}/image",
            data={"image": (io.BytesIO(b""), "AD001_empty.jpg")},
            content_type="multipart/form-data",
        )
        assert empty_res.status_code == 400
        assert "rỗng" in empty_res.get_json()["message"]

        # 3. Định dạng không hỗ trợ -> trả lỗi chi tiết
        bad_ext = client.post(
            f"/api/products/{p1['id']}/image",
            data={"image": (io.BytesIO(b"BMPdata"), "AD001.bmp")},
            content_type="multipart/form-data",
        )
        assert bad_ext.status_code == 400
        assert "Chỉ hỗ trợ ảnh" in bad_ext.get_json()["message"]

        # 4. Vượt dung lượng > 2MB -> trả lỗi chi tiết
        oversize = client.post(
            f"/api/products/{p1['id']}/image",
            data={"image": (io.BytesIO(b"0" * (2 * 1024 * 1024 + 10)), "AD001_big.jpg")},
            content_type="multipart/form-data",
        )
        assert oversize.status_code == 400
        assert "2MB" in oversize.get_json()["message"]

        # 5. Sản phẩm không tồn tại -> 404
        missing = client.post(
            "/api/products/999999/image",
            data={"image": (io.BytesIO(b"\xff\xd8\xff\xe0fakejpg"), "AD999.jpg")},
            content_type="multipart/form-data",
        )
        assert missing.status_code == 404
        assert "Không tìm thấy sản phẩm" in missing.get_json()["message"]
    finally:
        for p in uploaded_paths:
            if p.is_file():
                p.unlink()


def test_add_aodai_tab_and_standalone_page_drag_drop_compress_and_card_preview(client):
    import io
    from werkzeug.datastructures import FileStorage
    import them_anh_ao_dai
    from models import AoDaiProduct

    # 1. Kiểm tra #admin-tab-add-aodai & #cardPreviewModal trong trang chủ
    home_html = client.get("/").get_data(as_text=True)
    for snippet in (
        'id="admin-tab-add-aodai"',
        'id="aaDropZone"',
        'id="aaCompressInfo"',
        'id="btnPreviewAddAoDaiCard"',
        'id="cardPreviewModal"',
        'id="cardPreviewStage"',
        "handleAddAoDaiDrop",
        "openHomepageCardPreviewFromAddForm",
    ):
        assert snippet in home_html

    css_text = client.get("/static/css/style.css").get_data(as_text=True)
    for cls_name in (".aa-drop-zone", ".aa-compress-info", ".admin-img-drop-zone", ".card-preview-stage"):
        assert cls_name in css_text

    js_text = client.get("/static/js/app.js").get_data(as_text=True)
    for fn_name in (
        "processAddAoDaiFile",
        "handleAddAoDaiDrop",
        "compressProductImage",
        "buildHomepageProductCardPreviewHtml",
        "openHomepageCardPreviewFromAddForm",
        "previewHomepageCardForProduct",
        "handleAdminGridImageDrop",
        'imageSmoothingQuality = "high"',
    ):
        assert fn_name in js_text

    # 2. Kiểm tra trang /them-anh-ao-dai
    page_res = client.get("/them-anh-ao-dai")
    assert page_res.status_code == 200
    page_html = page_res.get_data(as_text=True)
    for snippet in (
        "drop-zone",
        "handleImageDrop",
        "compressImage",
        'imageSmoothingQuality = "high"',
        "openCardPreviewModal",
        "cardPreviewModal",
        "aspect-ratio: 3 / 4",
        "object-position: center 15%",
    ):
        assert snippet in page_html

    # 3. Kiểm tra API /api/products/images trả đủ dữ liệu cho khung card trang chủ
    client.post("/api/auth/login", json={"username": "admin", "password": "Admin@123"})
    img_res = client.get("/api/products/images")
    assert img_res.status_code == 200
    first_item = img_res.get_json()["products"][0]
    for field in ("ma_sp", "ten_sp", "loai_sp", "chat_lieu", "kich_co", "mau_sac", "gia_ban", "so_luong_ton", "trang_thai_ton", "mo_ta"):
        assert field in first_item

    # 4. Kiểm tra helper lưu Data URL vào DB khi chạy môi trường cloud/Render
    with aodai_app.app.app_context():
        prod = db.session.get(AoDaiProduct, first_item["id"])
        orig_flag = them_anh_ao_dai._should_use_inline_db_images
        them_anh_ao_dai._should_use_inline_db_images = lambda: True
        try:
            fs = FileStorage(stream=io.BytesIO(b"RIFFfakewebp"), filename="ad001.webp", content_type="image/webp")
            saved_url = them_anh_ao_dai.save_uploaded_file_for_product(prod, fs)
            assert saved_url.startswith("data:image/webp;base64,")
            assert prod.image_url == saved_url
        finally:
            them_anh_ao_dai._should_use_inline_db_images = orig_flag


def test_admin_only_profit_report_and_dashboard_visibility(client):
    from datetime import datetime, timezone
    from models import AoDaiProduct, Customer, Order, OrderItem, User

    # 1. Chưa đăng nhập -> 401
    assert client.get("/api/reports/profit").status_code == 401

    # 2. Tạo tài khoản manager (có view_reports nhưng KHÔNG có view_profit) & dữ liệu đơn hàng mẫu
    with aodai_app.app.app_context():
        mgr = User(
            username="manager_profit_test",
            full_name="Quản Lý Test",
            role="manager",
            is_active_account=True,
        )
        mgr.set_password("Manager@123")
        db.session.add(mgr)

        prod = AoDaiProduct.query.filter_by(ma_sp="AD001").first()
        assert prod is not None
        prod.gia_nhap = 500000

        cust = Customer.query.first()
        assert cust is not None

        order_done = Order(
            ma_don_hang="DH_PROFIT_1",
            khach_hang_id=cust.id,
            kenh_ban="Tại quầy",
            dia_chi_giao="123 Lê Lợi, Q1",
            so_dien_thoai_nhan="0901112223",
            trang_thai="Hoàn thành",
            tong_tien=1500000,
            giam_gia=100000,
            phi_ship=0,
            thanh_toan=1400000,
            ngay_dat=datetime(2026, 5, 10, 10, 0, tzinfo=timezone.utc),
        )
        order_pending = Order(
            ma_don_hang="DH_PROFIT_2",
            khach_hang_id=cust.id,
            kenh_ban="Online",
            dia_chi_giao="123 Lê Lợi, Q1",
            so_dien_thoai_nhan="0901112224",
            trang_thai="Chờ xác nhận",
            tong_tien=1500000,
            giam_gia=0,
            phi_ship=0,
            thanh_toan=1500000,
            ngay_dat=datetime(2026, 5, 11, 10, 0, tzinfo=timezone.utc),
        )
        order_cancelled = Order(
            ma_don_hang="DH_PROFIT_CANCEL",
            khach_hang_id=cust.id,
            kenh_ban="Online",
            dia_chi_giao="123 Lê Lợi, Q1",
            so_dien_thoai_nhan="0901112225",
            trang_thai="Đã hủy",
            tong_tien=1500000,
            giam_gia=0,
            phi_ship=0,
            thanh_toan=1500000,
            ngay_dat=datetime(2026, 5, 12, 10, 0, tzinfo=timezone.utc),
        )
        db.session.add_all([order_done, order_pending, order_cancelled])
        db.session.flush()
        db.session.add_all(
            [
                OrderItem(
                    order_id=order_done.id,
                    product_id=prod.id,
                    ma_sp=prod.ma_sp,
                    ten_sp=prod.ten_sp,
                    so_luong=1,
                    don_gia=1500000,
                    thanh_tien=1500000,
                ),
                OrderItem(
                    order_id=order_pending.id,
                    product_id=prod.id,
                    ma_sp=prod.ma_sp,
                    ten_sp=prod.ten_sp,
                    so_luong=1,
                    don_gia=1500000,
                    thanh_tien=1500000,
                ),
                OrderItem(
                    order_id=order_cancelled.id,
                    product_id=prod.id,
                    ma_sp=prod.ma_sp,
                    ten_sp=prod.ten_sp,
                    so_luong=1,
                    don_gia=1500000,
                    thanh_tien=1500000,
                ),
            ]
        )
        db.session.commit()

    # 3. Nhân viên (employee): bị chặn 403 và dashboard không lộ dữ liệu lợi nhuận
    assert client.post("/api/auth/login", json={"username": "staff", "password": "Staff@123"}).status_code == 200
    assert client.get("/api/reports/profit").status_code == 403
    staff_dash = client.get("/api/dashboard").get_json()
    assert staff_dash["can_view_profit"] is False
    assert "profit_summary" not in staff_dash
    assert "profit_by_product" not in staff_dash
    assert "estimated_profit" not in staff_dash["kpi"]
    assert "estimated_cost" not in staff_dash["kpi"]

    # 4. Quản lý (manager - có view_reports): xem được doanh thu nhưng KHÔNG xem được lợi nhuận
    assert (
        client.post(
            "/api/auth/login",
            json={"username": "manager_profit_test", "password": "Manager@123"},
        ).status_code
        == 200
    )
    assert client.get("/api/reports/profit").status_code == 403
    mgr_dash = client.get("/api/dashboard").get_json()
    assert mgr_dash["can_view_reports"] is True
    assert mgr_dash["can_view_profit"] is False
    assert "profit_summary" not in mgr_dash
    assert "profit_by_product" not in mgr_dash
    assert "estimated_profit" not in mgr_dash["kpi"]
    assert "estimated_cost" not in mgr_dash["kpi"]

    # 5. Admin: xem được cả dashboard profit lẫn /api/reports/profit & lọc ngày/trạng thái
    assert client.post("/api/auth/login", json={"username": "admin", "password": "Admin@123"}).status_code == 200
    adm_dash = client.get("/api/dashboard").get_json()
    assert adm_dash["can_view_profit"] is True
    assert "profit_summary" in adm_dash
    assert "profit_by_product" in adm_dash
    assert adm_dash["kpi"]["estimated_profit"] == adm_dash["profit_summary"]["profit"]
    assert adm_dash["profit_summary"]["profit"] == pytest.approx(
        adm_dash["profit_summary"]["revenue"] - adm_dash["profit_summary"]["total_cost"],
        rel=1e-6,
    )

    rep_res = client.get("/api/reports/profit?from_date=2026-05-01&to_date=2026-05-31")
    assert rep_res.status_code == 200
    rep = rep_res.get_json()
    assert rep["summary"]["revenue"] == pytest.approx(2900000.0)
    assert rep["summary"]["total_cost"] == pytest.approx(1000000.0)
    assert rep["summary"]["profit"] == pytest.approx(1900000.0)
    assert rep["summary"]["order_count"] == 2
    assert rep["summary"]["completed_order_count"] == 1
    assert rep["summary"]["completed_profit"] == pytest.approx(900000.0)

    rep_done = client.get("/api/reports/profit?from_date=2026-05-01&to_date=2026-05-31&only_completed=true").get_json()
    assert rep_done["summary"]["revenue"] == pytest.approx(1400000.0)
    assert rep_done["summary"]["total_cost"] == pytest.approx(500000.0)
    assert rep_done["summary"]["profit"] == pytest.approx(900000.0)

    bad_range = client.get("/api/reports/profit?from_date=2026-06-01&to_date=2026-05-01")
    assert bad_range.status_code == 400

    # 6. Kiểm tra UI assets cho card & bảng lợi nhuận chỉ Admin
    home_html = client.get("/").get_data(as_text=True)
    for snippet in ('id="kpiProfitCard"', 'id="adminProfitSection"', 'id="profitProductsBody"'):
        assert snippet in home_html
    assert "Chỉ Admin" not in home_html

    js_text = client.get("/static/js/app.js").get_data(as_text=True)
    for fn_name in ("clearAdminProfitUI", "renderAdminProfitReportData", "loadAdminProfitReport", "resetAdminProfitFilter"):
        assert fn_name in js_text

    css_text = client.get("/static/css/style.css").get_data(as_text=True)
    for cls_name in (".kpi-profit-card", ".admin-profit-panel", ".profit-mini-grid"):
        assert cls_name in css_text


def test_lightweight_webp_compression_and_catalog_backup_restore(client):
    import io
    import json
    from models import AoDaiProduct

    # 1. Kiểm tra UI nén ảnh siêu nhẹ (~180KB WebP) & nút Sao lưu / Khôi phục JSON
    home_html = client.get("/").get_data(as_text=True)
    for snippet in (
        'id="btnBackupCatalogJson"',
        'id="btnRestoreCatalogJson"',
        'id="restoreBackupFileInput"',
        "downloadCatalogBackup",
        "handleRestoreCatalogBackup",
    ):
        assert snippet in home_html

    js_text = client.get("/static/js/app.js").get_data(as_text=True)
    for snippet in (
        "TARGET_PRODUCT_IMAGE_BYTES = 180 * 1024",
        "compressImageForWeb",
        "compressBannerImage",
        "downloadCatalogBackup",
        "handleRestoreCatalogBackup",
        "/api/admin/backup/catalog",
        "/api/admin/restore/catalog",
    ):
        assert snippet in js_text

    standalone_html = client.get("/them-anh-ao-dai").get_data(as_text=True)
    assert "const targetBytes = 180 * 1024;" in standalone_html

    # 2. Phân quyền: chưa đăng nhập -> 401; nhân viên -> 403
    assert client.get("/api/admin/backup/catalog").status_code == 401
    assert client.post("/api/admin/restore/catalog", json={"products": []}).status_code == 401

    assert client.post("/api/auth/login", json={"username": "staff", "password": "Staff@123"}).status_code == 200
    assert client.get("/api/admin/backup/catalog").status_code == 403
    assert client.post("/api/admin/restore/catalog", json={"products": [{"ma_sp": "X", "ten_sp": "Y"}]}).status_code == 403

    # 3. Admin sao lưu catalog hiện tại
    assert client.post("/api/auth/login", json={"username": "admin", "password": "Admin@123"}).status_code == 200
    export_res = client.get("/api/admin/backup/catalog")
    assert export_res.status_code == 200
    backup_data = export_res.get_json()
    assert backup_data["success"] is True
    assert len(backup_data["products"]) >= 9
    assert len(backup_data["banners"]) >= 3
    assert len(backup_data["vouchers"]) >= 3

    # 4. Khôi phục sản phẩm mới + ảnh Data URL WebP & chặn XSS URL không hợp lệ
    restore_payload = {
        "products": [
            {
                "ma_sp": "AD_BACKUP_NEW",
                "ten_sp": "Áo Dài Khôi Phục Backup",
                "loai_sp": "Áo dài truyền thống",
                "chat_lieu": "Lụa tơ tằm",
                "kich_co": "M",
                "mau_sac": "Hồng sen",
                "mau_hex": "#c95b7b",
                "image_url": "data:image/webp;base64,UklGRh4AAABXRUJQVlA4TBEAAAAvAAAAAAfQ//73v/+BiOh/AAA=",
                "gia_nhap": 600000,
                "gia_ban": 1350000,
                "so_luong_ton": 8,
                "nguong_toi_thieu": 3,
                "mo_ta": "Mẫu khôi phục từ file backup JSON",
            },
            {
                "ma_sp": "AD_BACKUP_XSS",
                "ten_sp": "Áo Dài Chặn XSS",
                "gia_ban": 900000,
                "so_luong_ton": 2,
                "image_url": "javascript:alert(1)",
            },
        ],
        "banners": [
            {
                "title": "Banner Khôi Phục Từ Backup",
                "badge": "💾 Backup",
                "description": "Slide kiểm thử khôi phục JSON",
                "cta_label": "Xem ngay",
                "theme": "theme-tet",
                "sort_order": 9,
                "is_active": True,
            }
        ],
    }

    res_json = client.post("/api/admin/restore/catalog", json=restore_payload)
    assert res_json.status_code == 200
    r_data = res_json.get_json()
    assert r_data["created_products"] == 2
    assert r_data["restored_banners"] == 1

    # 5. Khôi phục dạng file multipart upload (.json) để cập nhật lại sản phẩm
    restore_payload["products"][0]["gia_ban"] = 1490000
    file_bytes = io.BytesIO(json.dumps(restore_payload, ensure_ascii=False).encode("utf-8"))
    res_file = client.post(
        "/api/admin/restore/catalog",
        data={"file": (file_bytes, "ao-dai-backup.json")},
        content_type="multipart/form-data",
    )
    assert res_file.status_code == 200
    assert res_file.get_json()["updated_products"] == 2

    with aodai_app.app.app_context():
        restored = AoDaiProduct.query.filter_by(ma_sp="AD_BACKUP_NEW").first()
        assert restored is not None
        assert restored.gia_ban == 1490000
        assert restored.image_url.startswith("data:image/webp;base64,")
        xss_prod = AoDaiProduct.query.filter_by(ma_sp="AD_BACKUP_XSS").first()
        assert xss_prod is not None
        assert (xss_prod.image_url or "") == ""

    # 6. Đảm bảo saveCart tránh tràn localStorage Data URL & Tra cứu đơn hiển thị đơn vừa đặt
    assert "compactCart" in js_text
    assert "renderTrackRecentOrders" in js_text





