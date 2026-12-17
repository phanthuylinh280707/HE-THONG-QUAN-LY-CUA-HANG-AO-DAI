import os
from datetime import datetime, date
from functools import wraps
from urllib.parse import quote_plus
from appointment import LichHen
from appointment_repository import KhoLichHen
from appointment_service import DichVuLichHen

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from flask import Flask, jsonify, render_template, request
from flask_login import (
    LoginManager,
    current_user,
    login_required,
    login_user,
    logout_user,
)
from sqlalchemy import inspect, or_, text

from models import (
    ORDER_STATUSES,
    PAYMENT_METHODS,
    ROLES,
    AoDaiProduct,
    Customer,
    Order,
    OrderItem,
    StockReceipt,
    User,
    Voucher,
    db,
)
from routes.store import (
    BANK_TRANSFER_INFO,
    FREE_SHIPPING_THRESHOLD,
    SHIPPING_FEE,
    calculate_voucher_discount,
    get_active_vouchers,
    seed_default_vouchers,
    store_bp,
)

def _pick_odbc_driver() -> str:
    env_driver = os.environ.get("SQL_DRIVER", "").strip()
    if env_driver:
        return env_driver
    try:
        import pyodbc
        installed = pyodbc.drivers()
        for preferred in (
            "ODBC Driver 17 for SQL Server",
            "ODBC Driver 18 for SQL Server",
            "SQL Server",
        ):
            if preferred in installed:
                return preferred
    except Exception:
        pass
    return "ODBC Driver 17 for SQL Server"


def build_odbc_connection_string(database: str | None = None) -> str:
    driver = _pick_odbc_driver()
    server = os.environ.get("SQL_SERVER", r".\SQLEXPRESS").strip()
    db_name = (database or os.environ.get("SQL_DATABASE", "QuanLyCuaHangAoDai")).strip()
    user = os.environ.get("SQL_USER", "").strip()
    password = os.environ.get("SQL_PASSWORD", "").strip()

    parts = [
        f"DRIVER={{{driver}}}",
        f"SERVER={server}",
        f"DATABASE={db_name}",
        "TrustServerCertificate=yes",
    ]
    if user:
        parts.append(f"UID={user}")
        parts.append(f"PWD={password}")
    else:
        parts.append("Trusted_Connection=yes")
    return ";".join(parts) + ";"


def build_database_uri() -> str:
    # 1. Ưu tiên biến DATABASE_URL nếu được cấu hình
    direct_url = os.environ.get("DATABASE_URL", "").strip()
    if direct_url:
        return direct_url

    # 2. Nếu chạy trên Windows (local) hoặc có khai báo SQL_SERVER + cài pyodbc -> dùng SQL Server
    has_explicit_sql_server = bool(os.environ.get("SQL_SERVER", "").strip())
    if os.name == "nt" or has_explicit_sql_server:
        try:
            import pyodbc  # noqa: F401
            odbc_str = build_odbc_connection_string()
            return f"mssql+pyodbc:///?odbc_connect={quote_plus(odbc_str)}"
        except ImportError:
            pass

    # 3. Fallback an toàn cho môi trường Linux cloud (như Render Free) khi chưa cấu hình DATABASE_URL
    return "sqlite:///quan_ly_cua_hang_ao_dai_v2.db"


def ensure_sqlserver_database():
    """Tự động tạo database trên SQL Server nếu đang dùng mssql+pyodbc."""
    uri = app.config.get("SQLALCHEMY_DATABASE_URI", "")
    if not uri.startswith("mssql+pyodbc"):
        return
    try:
        import pyodbc
        db_name = os.environ.get("SQL_DATABASE", "QuanLyCuaHangAoDai").strip()
        master_conn_str = build_odbc_connection_string(database="master")
        conn = pyodbc.connect(master_conn_str, autocommit=True, timeout=5)
        cursor = conn.cursor()
        cursor.execute(
            "IF DB_ID(?) IS NULL EXEC('CREATE DATABASE [' + ? + ']')",
            (db_name, db_name),
        )
        cursor.close()
        conn.close()
    except Exception as exc:
        print(f"[SQL Server] Không thể tự kiểm tra/tạo database: {exc}")


app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "aodai-secret-key-2026")
app.config["SQLALCHEMY_DATABASE_URI"] = build_database_uri()
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"pool_pre_ping": True}
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

db.init_app(app)

login_manager = LoginManager()
login_manager.init_app(app)

app.register_blueprint(store_bp)

# Khoi tao dich vu quan ly lich hen
kho_lich_hen = KhoLichHen()
dich_vu_lich_hen = DichVuLichHen(kho_lich_hen)


# =========================================================
# HELPER UTILITIES
# =========================================================


def json_body():
    raw = request.get_json(silent=True)
    return raw if isinstance(raw, dict) else {}


def parse_int(val, default=None):
    try:
        if isinstance(val, bool):
            return default
        return int(val)
    except (TypeError, ValueError):
        return default


def parse_float(val, default=None):
    try:
        if isinstance(val, bool):
            return default
        return float(val)
    except (TypeError, ValueError):
        return default


def count_active_admins() -> int:
    return User.query.filter_by(role="admin", is_active_account=True).count()


def generate_code(prefix: str, model, column_name: str) -> str:
    stamp = datetime.utcnow().strftime("%y%m%d")
    base_count = model.query.count() + 1
    while True:
        candidate = f"{prefix}{stamp}{base_count:03d}"
        exists = model.query.filter(getattr(model, column_name) == candidate).first()
        if not exists:
            return candidate
        base_count += 1


# =========================================================
# AUTH & PERMISSION DECORATORS
# =========================================================

@login_manager.user_loader
def load_user(user_id):
    uid = parse_int(user_id)
    if uid is None:
        return None
    return db.session.get(User, uid)


@login_manager.unauthorized_handler
def unauthorized():
    return jsonify({"success": False, "message": "Vui lòng đăng nhập để sử dụng."}), 401


def permission_required(permission: str):
    def decorator(fn):
        @wraps(fn)
        @login_required
        def wrapper(*args, **kwargs):
            if not current_user.has_permission(permission):
                return jsonify(
                    {"success": False, "message": "Bạn không có quyền thực hiện thao tác này."}
                ), 403
            return fn(*args, **kwargs)
        return wrapper
    return decorator


# =========================================================
# MAIN WEB ROUTE
# =========================================================

@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/health")
def api_health():
    return jsonify({"success": True, "status": "ok"})


# =========================================================
# PUBLIC STOREFRONT & CART CHECKOUT APIs (KHÁCH HÀNG)
# =========================================================

@app.get("/api/store/products")
def api_store_products():
    q = (request.args.get("q") or "").strip()
    loai_sp = (request.args.get("loai_sp") or "").strip()
    kich_co = (request.args.get("kich_co") or "").strip().upper()
    stock_filter = (request.args.get("stock") or "").strip()
    price_range = (request.args.get("price_range") or "").strip()
    sort_by = (request.args.get("sort") or "default").strip()

    query = AoDaiProduct.query.filter(AoDaiProduct.trang_thai == "Đang kinh doanh")

    if q:
        pattern = f"%{q}%"
        query = query.filter(
            or_(
                AoDaiProduct.ten_sp.ilike(pattern),
                AoDaiProduct.ma_sp.ilike(pattern),
                AoDaiProduct.chat_lieu.ilike(pattern),
                AoDaiProduct.mau_sac.ilike(pattern),
                AoDaiProduct.mo_ta.ilike(pattern),
            )
        )
    if loai_sp and loai_sp != "Tất cả":
        query = query.filter(AoDaiProduct.loai_sp == loai_sp)
    if kich_co and kich_co != "TẤT CẢ":
        query = query.filter(AoDaiProduct.kich_co == kich_co)
    if stock_filter == "in_stock":
        query = query.filter(AoDaiProduct.so_luong_ton > 0)
    if price_range == "under_1m":
        query = query.filter(AoDaiProduct.gia_ban < 1000000)
    elif price_range == "1m_2m":
        query = query.filter(
            AoDaiProduct.gia_ban >= 1000000, AoDaiProduct.gia_ban <= 2000000
        )
    elif price_range == "over_2m":
        query = query.filter(AoDaiProduct.gia_ban > 2000000)

    if sort_by == "price_asc":
        query = query.order_by(AoDaiProduct.gia_ban.asc())
    elif sort_by == "price_desc":
        query = query.order_by(AoDaiProduct.gia_ban.desc())
    else:
        query = query.order_by(AoDaiProduct.id.asc())

    products = query.all()
    all_categories = sorted(
        {
            row[0]
            for row in db.session.query(AoDaiProduct.loai_sp)
            .filter(AoDaiProduct.trang_thai == "Đang kinh doanh")
            .distinct()
            .all()
        }
    )
    all_sizes = sorted(
        {
            row[0]
            for row in db.session.query(AoDaiProduct.kich_co)
            .filter(AoDaiProduct.trang_thai == "Đang kinh doanh")
            .distinct()
            .all()
        }
    )

    # Tính số lượng đã bán cho từng sản phẩm (từ các đơn không bị hủy)
    sold_rows = (
        db.session.query(OrderItem.product_id, db.func.sum(OrderItem.so_luong))
        .join(Order, Order.id == OrderItem.order_id)
        .filter(Order.trang_thai != "Đã hủy")
        .group_by(OrderItem.product_id)
        .all()
    )
    sold_map = {pid: int(qty or 0) for pid, qty in sold_rows}

    def serialize_store_product(p):
        d = p.to_dict()
        d["da_ban"] = sold_map.get(p.id, 0)
        return d

    serialized_products = [serialize_store_product(p) for p in products]

    # Top 3 sản phẩm nổi bật / bán chạy (ưu tiên bán nhiều + còn hàng + giá trị cao)
    active_all = (
        AoDaiProduct.query.filter(AoDaiProduct.trang_thai == "Đang kinh doanh").all()
    )
    featured_sorted = sorted(
        active_all,
        key=lambda p: (
            1 if p.so_luong_ton > 0 else 0,
            sold_map.get(p.id, 0),
            p.gia_ban,
        ),
        reverse=True,
    )[:3]
    featured_products = [serialize_store_product(p) for p in featured_sorted]

    return jsonify(
        {
            "success": True,
            "products": serialized_products,
            "featured_products": featured_products,
            "categories": all_categories,
            "sizes": all_sizes,
            "vouchers": [v.to_dict() for v in get_active_vouchers()],
            "shipping_fee": SHIPPING_FEE,
            "free_shipping_threshold": FREE_SHIPPING_THRESHOLD,
            "bank_info": BANK_TRANSFER_INFO,
        }
    )


@app.get("/api/store/orders/lookup")
def api_store_order_lookup():
    q = (request.args.get("q") or "").strip()
    if not q:
        return jsonify(
            {"success": False, "message": "Vui lòng nhập mã đơn hàng hoặc số điện thoại."}
        ), 400

    orders = (
        Order.query.filter(
            or_(
                Order.ma_don_hang.ilike(q),
                Order.so_dien_thoai_nhan == q,
            )
        )
        .order_by(Order.id.desc())
        .all()
    )
    return jsonify({"success": True, "orders": [o.to_dict() for o in orders]})


# =========================================================
# AUTH ROUTES (QUẢN TRỊ)
# =========================================================

@app.post("/api/auth/login")
def api_login():
    data = json_body()
    username = (data.get("username") or "").strip().lower()
    password = data.get("password") or ""
    if not username or not password:
        return jsonify({"success": False, "message": "Vui lòng nhập tài khoản và mật khẩu."}), 400

    user = User.query.filter_by(username=username).first()
    if not user or not user.check_password(password):
        return jsonify({"success": False, "message": "Sai tài khoản hoặc mật khẩu."}), 401
    if not user.is_active_account:
        return jsonify({"success": False, "message": "Tài khoản đã bị khóa."}), 403

    login_user(user)
    return jsonify({"success": True, "message": "Đăng nhập thành công.", "user": user.to_dict()})


@app.post("/api/auth/logout")
@login_required
def api_logout():
    logout_user()
    return jsonify({"success": True, "message": "Đã đăng xuất."})


@app.get("/api/auth/me")
@login_required
def api_me():
    return jsonify({"success": True, "user": current_user.to_dict()})


# =========================================================
# DASHBOARD & ANALYTICS
# =========================================================

@app.get("/api/dashboard")
@login_required
def api_dashboard():
    products = AoDaiProduct.query.all()
    orders = Order.query.all()
    customers_count = Customer.query.count()

    alerts = [p.to_dict() for p in products if p.can_canh_bao]
    valid_orders = [o for o in orders if o.trang_thai != "Đã hủy"]
    revenue = sum(o.thanh_toan for o in valid_orders)
    online_orders = sum(1 for o in orders if o.kenh_ban == "Online")
    pending_orders = sum(1 for o in orders if o.trang_thai == "Chờ xác nhận")

    return jsonify(
        {
            "success": True,
            "kpi": {
                "total_products": len(products),
                "total_stock": sum(p.so_luong_ton for p in products),
                "low_stock_count": len(alerts),
                "total_orders": len(orders),
                "online_orders": online_orders,
                "pending_orders": pending_orders,
                "total_customers": customers_count,
                "revenue": revenue,
            },
            "alerts": alerts,
        }
    )


# =========================================================
# PRODUCTS CRUD & THRESHOLD
# =========================================================

@app.get("/api/products")
@login_required
def api_get_products():
    q = (request.args.get("q") or "").strip()
    query = AoDaiProduct.query
    if q:
        pattern = f"%{q}%"
        query = query.filter(
            or_(
                AoDaiProduct.ma_sp.ilike(pattern),
                AoDaiProduct.ten_sp.ilike(pattern),
                AoDaiProduct.loai_sp.ilike(pattern),
                AoDaiProduct.mau_sac.ilike(pattern),
            )
        )
    items = query.order_by(AoDaiProduct.id.asc()).all()
    return jsonify({"success": True, "products": [p.to_dict() for p in items]})


@app.post("/api/products")
@permission_required("manage_products")
def api_create_product():
    data = json_body()
    ma_sp = (data.get("ma_sp") or "").strip().upper()
    ten_sp = (data.get("ten_sp") or "").strip()
    if not ma_sp or not ten_sp:
        return jsonify(
            {"success": False, "message": "Mã sản phẩm và tên sản phẩm không được để trống."}
        ), 400
    if AoDaiProduct.query.filter_by(ma_sp=ma_sp).first():
        return jsonify({"success": False, "message": f"Mã sản phẩm '{ma_sp}' đã tồn tại."}), 409

    gia_ban = parse_float(data.get("gia_ban"))
    so_luong_ton = parse_int(data.get("so_luong_ton"), 0)
    nguong_toi_thieu = parse_int(data.get("nguong_toi_thieu"), 5)

    if gia_ban is None or gia_ban <= 0 or so_luong_ton is None or so_luong_ton < 0 or nguong_toi_thieu is None or nguong_toi_thieu < 0:
        return jsonify(
            {"success": False, "message": "Giá bán phải > 0 và số lượng/ngưỡng không được âm."}
        ), 400

    prod = AoDaiProduct(
        ma_sp=ma_sp,
        ten_sp=ten_sp,
        loai_sp=(data.get("loai_sp") or "Áo dài truyền thống").strip(),
        chat_lieu=(data.get("chat_lieu") or "Lụa tơ tằm").strip(),
        kich_co=(data.get("kich_co") or "M").strip().upper(),
        mau_sac=(data.get("mau_sac") or "Đỏ son").strip(),
        mau_hex=(data.get("mau_hex") or "#8b1e24").strip(),
        image_url=(data.get("image_url") or "").strip() or None,
        gia_ban=gia_ban,
        so_luong_ton=so_luong_ton,
        nguong_toi_thieu=nguong_toi_thieu,
        trang_thai=(data.get("trang_thai") or "Đang kinh doanh").strip(),
        mo_ta=(data.get("mo_ta") or "").strip(),
    )
    db.session.add(prod)
    db.session.commit()
    return jsonify({"success": True, "product": prod.to_dict()}), 201


@app.put("/api/products/<int:prod_id>")
@permission_required("manage_products")
def api_update_product(prod_id):
    prod = db.session.get(AoDaiProduct, prod_id)
    if not prod:
        return jsonify({"success": False, "message": "Không tìm thấy sản phẩm."}), 404

    data = json_body()
    if "ten_sp" in data and str(data["ten_sp"]).strip():
        prod.ten_sp = str(data["ten_sp"]).strip()
    if "loai_sp" in data:
        prod.loai_sp = str(data["loai_sp"] or "").strip()
    if "chat_lieu" in data:
        prod.chat_lieu = str(data["chat_lieu"] or "").strip()
    if "kich_co" in data:
        prod.kich_co = str(data["kich_co"] or "").strip().upper()
    if "mau_sac" in data:
        prod.mau_sac = str(data["mau_sac"] or "").strip()
    if "mau_hex" in data and str(data["mau_hex"]).strip():
        prod.mau_hex = str(data["mau_hex"]).strip()
    if "image_url" in data:
        prod.image_url = str(data["image_url"] or "").strip() or None
    if "gia_ban" in data:
        val = parse_float(data["gia_ban"])
        if val is None or val <= 0:
            return jsonify({"success": False, "message": "Giá bán phải > 0."}), 400
        prod.gia_ban = val
    if "so_luong_ton" in data:
        val = parse_int(data["so_luong_ton"])
        if val is None or val < 0:
            return jsonify({"success": False, "message": "Số lượng tồn không được âm."}), 400
        prod.so_luong_ton = val
    if "nguong_toi_thieu" in data:
        val = parse_int(data["nguong_toi_thieu"])
        if val is None or val < 0:
            return jsonify({"success": False, "message": "Ngưỡng tối thiểu không được âm."}), 400
        prod.nguong_toi_thieu = val
    if "trang_thai" in data:
        prod.trang_thai = str(data["trang_thai"] or "Đang kinh doanh").strip()
    if "mo_ta" in data:
        prod.mo_ta = str(data["mo_ta"] or "").strip()

    db.session.commit()
    return jsonify({"success": True, "product": prod.to_dict()})


@app.put("/api/products/<int:prod_id>/threshold")
@permission_required("manage_inventory")
def api_update_threshold(prod_id):
    prod = db.session.get(AoDaiProduct, prod_id)
    if not prod:
        return jsonify({"success": False, "message": "Không tìm thấy sản phẩm."}), 404
    val = parse_int(json_body().get("nguong_toi_thieu"))
    if val is None or val < 0:
        return jsonify({"success": False, "message": "Ngưỡng tồn kho tối thiểu không hợp lệ."}), 400
    prod.nguong_toi_thieu = val
    db.session.commit()
    return jsonify({"success": True, "product": prod.to_dict()})


@app.delete("/api/products/<int:prod_id>")
@permission_required("manage_products")
def api_delete_product(prod_id):
    prod = db.session.get(AoDaiProduct, prod_id)
    if not prod:
        return jsonify({"success": False, "message": "Không tìm thấy sản phẩm."}), 404
    if prod.order_items or prod.phieu_nhaps:
        return jsonify(
            {"success": False, "message": "Không thể xóa sản phẩm đã có đơn hàng hoặc phiếu nhập."}
        ), 400
    db.session.delete(prod)
    db.session.commit()
    return jsonify({"success": True, "message": "Đã xóa sản phẩm."})


# =========================================================
# STOCK RECEIPTS (NHẬP HÀNG)
# =========================================================

@app.get("/api/stock-receipts")
@login_required
def api_get_receipts():
    rows = StockReceipt.query.order_by(StockReceipt.id.desc()).all()
    return jsonify({"success": True, "receipts": [r.to_dict() for r in rows]})


@app.post("/api/stock-receipts")
@permission_required("manage_inventory")
def api_create_receipt():
    data = json_body()
    ma_phieu = (data.get("ma_phieu") or "").strip().upper() or generate_code(
        "PN", StockReceipt, "ma_phieu"
    )
    nha_cung_cap = (data.get("nha_cung_cap") or "").strip()
    product_id = parse_int(data.get("product_id"))
    if not nha_cung_cap or product_id is None:
        return jsonify({"success": False, "message": "Thiếu nhà cung cấp hoặc sản phẩm."}), 400
    if StockReceipt.query.filter_by(ma_phieu=ma_phieu).first():
        return jsonify({"success": False, "message": f"Mã phiếu '{ma_phieu}' đã tồn tại."}), 409

    prod = db.session.get(AoDaiProduct, product_id)
    if not prod:
        return jsonify({"success": False, "message": "Không tìm thấy sản phẩm."}), 404

    sl = parse_int(data.get("so_luong_nhap"))
    don_gia = parse_float(data.get("don_gia_nhap"))
    if sl is None or sl <= 0 or don_gia is None or don_gia < 0:
        return jsonify(
            {"success": False, "message": "Số lượng nhập phải > 0 và đơn giá không được âm."}
        ), 400

    tong_tien = sl * don_gia
    prod.so_luong_ton += sl
    receipt = StockReceipt(
        ma_phieu=ma_phieu,
        nha_cung_cap=nha_cung_cap,
        product_id=prod.id,
        so_luong_nhap=sl,
        don_gia_nhap=don_gia,
        tong_tien=tong_tien,
        ghi_chu=(data.get("ghi_chu") or "").strip(),
    )
    db.session.add(receipt)
    db.session.commit()
    return jsonify({"success": True, "receipt": receipt.to_dict()}), 201


# =========================================================
# CUSTOMERS (KHÁCH HÀNG)
# =========================================================

@app.get("/api/customers")
@login_required
def api_get_customers():
    q = (request.args.get("q") or "").strip()
    query = Customer.query
    if q:
        pattern = f"%{q}%"
        query = query.filter(
            or_(
                Customer.ma_kh.ilike(pattern),
                Customer.ho_ten.ilike(pattern),
                Customer.so_dien_thoai.ilike(pattern),
            )
        )
    rows = query.order_by(Customer.id.desc()).all()
    return jsonify({"success": True, "customers": [c.to_dict() for c in rows]})


@app.post("/api/customers")
@permission_required("manage_customers")
def api_create_customer():
    data = json_body()
    ma_kh = (data.get("ma_kh") or "").strip().upper() or generate_code("KH", Customer, "ma_kh")
    ho_ten = (data.get("ho_ten") or "").strip()
    if not ho_ten:
        return jsonify({"success": False, "message": "Họ tên khách hàng không được để trống."}), 400
    if Customer.query.filter_by(ma_kh=ma_kh).first():
        return jsonify({"success": False, "message": f"Mã khách hàng '{ma_kh}' đã tồn tại."}), 409

    cust = Customer(
        ma_kh=ma_kh,
        ho_ten=ho_ten,
        so_dien_thoai=(data.get("so_dien_thoai") or "").strip(),
        email=(data.get("email") or "").strip(),
        dia_chi=(data.get("dia_chi") or "").strip(),
    )
    db.session.add(cust)
    db.session.commit()
    return jsonify({"success": True, "customer": cust.to_dict()}), 201


# =========================================================
# ORDERS (QUẢN LÝ ĐƠN HÀNG)
# =========================================================

@app.get("/api/orders")
@login_required
def api_get_orders():
    status = (request.args.get("status") or "").strip()
    query = Order.query
    if status and status != "Tất cả":
        query = query.filter(Order.trang_thai == status)
    rows = query.order_by(Order.id.desc()).all()
    return jsonify({"success": True, "orders": [o.to_dict() for o in rows]})


@app.post("/api/orders")
@permission_required("manage_orders")
def api_create_order():
    data = json_body()
    ma_don_hang = (data.get("ma_don_hang") or "").strip().upper() or generate_code(
        "DH", Order, "ma_don_hang"
    )
    khach_hang_id = parse_int(data.get("khach_hang_id"))
    dia_chi_giao = (data.get("dia_chi_giao") or "").strip()
    sdt_nhan = (data.get("so_dien_thoai_nhan") or "").strip()

    # Hỗ trợ cả mảng `items` lẫn dạng đơn lẻ `product_id` + `so_luong`
    raw_items = data.get("items")
    if not raw_items and data.get("product_id"):
        raw_items = [{"product_id": data.get("product_id"), "so_luong": data.get("so_luong", 1)}]

    if khach_hang_id is None or not raw_items or not dia_chi_giao or not sdt_nhan:
        return jsonify({"success": False, "message": "Vui lòng nhập đầy đủ thông tin đơn hàng."}), 400
    if Order.query.filter_by(ma_don_hang=ma_don_hang).first():
        return jsonify({"success": False, "message": f"Mã đơn hàng '{ma_don_hang}' đã tồn tại."}), 409

    cust = db.session.get(Customer, khach_hang_id)
    if not cust:
        return jsonify({"success": False, "message": "Khách hàng không tồn tại."}), 404

    giam_gia = parse_float(data.get("giam_gia"), 0.0)
    if giam_gia is None or giam_gia < 0:
        return jsonify({"success": False, "message": "Giảm giá không được âm."}), 400

    parsed_items = []
    tong_tien = 0.0
    for entry in raw_items:
        pid = parse_int(entry.get("product_id"))
        sl = parse_int(entry.get("so_luong"), 1)
        if pid is None or sl is None or sl <= 0:
            return jsonify({"success": False, "message": "Sản phẩm hoặc số lượng không hợp lệ."}), 400
        prod = db.session.get(AoDaiProduct, pid)
        if not prod:
            return jsonify({"success": False, "message": "Sản phẩm không tồn tại."}), 404
        if prod.so_luong_ton < sl:
            return jsonify(
                {"success": False, "message": f"'{prod.ten_sp}' chỉ còn {prod.so_luong_ton} sản phẩm."}
            ), 400
        line_total = prod.gia_ban * sl
        tong_tien += line_total
        parsed_items.append((prod, sl, line_total))

    if giam_gia > tong_tien:
        return jsonify({"success": False, "message": "Giảm giá không được lớn hơn tổng tiền."}), 400

    thanh_toan = tong_tien - giam_gia
    order = Order(
        ma_don_hang=ma_don_hang,
        khach_hang_id=cust.id,
        tong_tien=tong_tien,
        giam_gia=giam_gia,
        thanh_toan=thanh_toan,
        phuong_thuc_tt=(data.get("phuong_thuc_tt") or "Thanh toán tại cửa hàng").strip(),
        kenh_ban="Tại quầy",
        dia_chi_giao=dia_chi_giao,
        so_dien_thoai_nhan=sdt_nhan,
        trang_thai="Chờ xác nhận",
        ghi_chu=(data.get("ghi_chu") or "").strip(),
    )
    db.session.add(order)
    db.session.flush()

    for prod, sl, line_total in parsed_items:
        prod.so_luong_ton -= sl
        db.session.add(
            OrderItem(
                order_id=order.id,
                product_id=prod.id,
                ma_sp=prod.ma_sp,
                ten_sp=prod.ten_sp,
                kich_co=prod.kich_co,
                mau_sac=prod.mau_sac,
                so_luong=sl,
                don_gia=prod.gia_ban,
                thanh_tien=line_total,
            )
        )

    db.session.commit()
    return jsonify({"success": True, "order": order.to_dict()}), 201


@app.put("/api/orders/<int:order_id>/status")
@permission_required("manage_orders")
def api_update_order_status(order_id):
    order = db.session.get(Order, order_id)
    if not order:
        return jsonify({"success": False, "message": "Không tìm thấy đơn hàng."}), 404
    new_status = (json_body().get("trang_thai") or "").strip()
    if new_status not in ORDER_STATUSES:
        return jsonify({"success": False, "message": "Trạng thái không hợp lệ."}), 400

    # Nếu chuyển sang Đã hủy -> hoàn tồn kho cho toàn bộ sản phẩm trong đơn
    if order.trang_thai != "Đã hủy" and new_status == "Đã hủy":
        for item in order.items:
            if item.san_pham:
                item.san_pham.so_luong_ton += item.so_luong

    # Nếu khôi phục từ Đã hủy -> kiểm tra đủ tồn kho rồi trừ lại
    elif order.trang_thai == "Đã hủy" and new_status != "Đã hủy":
        for item in order.items:
            if not item.san_pham or item.san_pham.so_luong_ton < item.so_luong:
                return jsonify(
                    {
                        "success": False,
                        "message": f"Không đủ tồn kho để khôi phục '{item.ten_sp}'.",
                    }
                ), 400
        for item in order.items:
            item.san_pham.so_luong_ton -= item.so_luong

    order.trang_thai = new_status
    db.session.commit()
    return jsonify({"success": True, "order": order.to_dict()})


# =========================================================
# ADMIN ACCOUNT MANAGEMENT
# =========================================================

@app.get("/api/admin/users")
@permission_required("manage_accounts")
def api_get_users():
    users = User.query.order_by(User.id.asc()).all()
    return jsonify({"success": True, "users": [u.to_dict() for u in users]})


@app.post("/api/admin/users")
@permission_required("manage_accounts")
def api_create_user():
    data = json_body()
    username = (data.get("username") or "").strip().lower()
    full_name = (data.get("full_name") or "").strip()
    password = data.get("password") or ""
    role = data.get("role") or "employee"

    if not username or not full_name or len(password) < 8 or role not in ROLES:
        return jsonify(
            {"success": False, "message": "Thông tin không hợp lệ (mật khẩu tối thiểu 8 ký tự)."}
        ), 400
    if User.query.filter_by(username=username).first():
        return jsonify({"success": False, "message": "Tên đăng nhập đã tồn tại."}), 409

    u = User(username=username, full_name=full_name, role=role, is_active_account=True)
    u.set_password(password)
    db.session.add(u)
    db.session.commit()
    return jsonify({"success": True, "user": u.to_dict()}), 201


@app.put("/api/admin/users/<int:user_id>/status")
@permission_required("manage_accounts")
def api_update_user_status(user_id):
    u = db.session.get(User, user_id)
    if not u:
        return jsonify({"success": False, "message": "Không tìm thấy tài khoản."}), 404
    active = json_body().get("active")
    if not isinstance(active, bool):
        return jsonify({"success": False, "message": "Trạng thái phải là true/false."}), 400
    if u.id == current_user.id and not active:
        return jsonify(
            {"success": False, "message": "Không thể tự khóa tài khoản đang đăng nhập."}
        ), 400
    if u.role == "admin" and u.is_active_account and not active and count_active_admins() <= 1:
        return jsonify(
            {"success": False, "message": "Không thể khóa Admin hoạt động cuối cùng."}
        ), 400

    u.is_active_account = active
    db.session.commit()
    return jsonify({"success": True, "user": u.to_dict()})


@app.put("/api/admin/users/<int:user_id>/role")
@permission_required("manage_accounts")
def api_update_user_role(user_id):
    u = db.session.get(User, user_id)
    if not u:
        return jsonify({"success": False, "message": "Không tìm thấy tài khoản."}), 404
    role = (json_body().get("role") or "").strip()
    if role not in ROLES:
        return jsonify({"success": False, "message": "Vai trò không hợp lệ."}), 400
    if u.role == "admin" and role != "admin" and u.is_active_account and count_active_admins() <= 1:
        return jsonify(
            {"success": False, "message": "Không thể hạ quyền Admin hoạt động cuối cùng."}
        ), 400

    u.role = role
    db.session.commit()
    return jsonify({"success": True, "user": u.to_dict()})


# =========================================================
# SEED INITIAL DATA & RUN
# =========================================================

def _ensure_missing_columns():
    """Tự động bổ sung cột mới nếu bảng đã tồn tại từ bản trước."""
    try:
        inspector = inspect(db.engine)
        is_mssql = db.engine.dialect.name == "mssql"
        add_kw = "ADD" if is_mssql else "ADD COLUMN"
        if inspector.has_table("san_pham_ao_dai"):
            cols = {col["name"] for col in inspector.get_columns("san_pham_ao_dai")}
            if "image_url" not in cols:
                with db.engine.begin() as conn:
                    conn.execute(text(f"ALTER TABLE san_pham_ao_dai {add_kw} image_url VARCHAR(500)"))
        if inspector.has_table("don_hang"):
            order_cols = {col["name"] for col in inspector.get_columns("don_hang")}
            with db.engine.begin() as conn:
                if "phi_ship" not in order_cols:
                    conn.execute(text(f"ALTER TABLE don_hang {add_kw} phi_ship FLOAT NOT NULL DEFAULT 0"))
                if "goi_qua" not in order_cols:
                    bool_type = "BIT" if is_mssql else "BOOLEAN"
                    conn.execute(text(f"ALTER TABLE don_hang {add_kw} goi_qua {bool_type} NOT NULL DEFAULT 0"))
                if "loi_chuc_thiep" not in order_cols:
                    text_type = "NVARCHAR(MAX)" if is_mssql else "TEXT"
                    conn.execute(text(f"ALTER TABLE don_hang {add_kw} loi_chuc_thiep {text_type}"))
    except Exception as exc:
        print(f"[DB Migration] Bỏ qua kiểm tra cột: {exc}")


def seed_data():
    db.create_all()
    _ensure_missing_columns()
    if not User.query.first():
        seed_users = [
            ("admin", "Quản Trị Viên", "Admin@123", "admin"),
            ("manager", "Quản Lý Cửa Hàng", "Manager@123", "manager"),
            ("staff", "Nhân Viên Bán Hàng", "Staff@123", "employee"),
        ]
        for uname, fname, pwd, role in seed_users:
            u = User(username=uname, full_name=fname, role=role, is_active_account=True)
            u.set_password(pwd)
            db.session.add(u)

    if not AoDaiProduct.query.first():
        db.session.add_all(
            [
                AoDaiProduct(
                    ma_sp="AD001",
                    ten_sp="Áo Dài Lụa Tơ Tằm Tím Huế",
                    loai_sp="Áo dài truyền thống",
                    chat_lieu="Lụa tơ tằm Hà Đông",
                    kich_co="M",
                    mau_sac="Tím Huế",
                    mau_hex="#6d3b7d",
                    gia_ban=1450000,
                    so_luong_ton=12,
                    nguong_toi_thieu=5,
                    mo_ta="Áo dài truyền thống mềm mại, tà rủ thướt tha, phù hợp dự lễ và chụp ảnh.",
                ),
                AoDaiProduct(
                    ma_sp="AD002",
                    ten_sp="Áo Dài Cách Tân Thêu Sen Vàng",
                    loai_sp="Áo dài cách tân",
                    chat_lieu="Đũi tơ cao cấp",
                    kich_co="S",
                    mau_sac="Vàng nhạt",
                    mau_hex="#d4a03e",
                    gia_ban=1150000,
                    so_luong_ton=4,
                    nguong_toi_thieu=5,
                    mo_ta="Thiết kế tay lỡ trẻ trung, họa tiết sen thêu tay tinh xảo.",
                ),
                AoDaiProduct(
                    ma_sp="AD003",
                    ten_sp="Áo Dài Cưới Gấm Hoàng Gia Đỏ Son",
                    loai_sp="Áo dài cưới hỏi",
                    chat_lieu="Gấm Thượng Hải",
                    kich_co="L",
                    mau_sac="Đỏ son",
                    mau_hex="#9c1c22",
                    gia_ban=2950000,
                    so_luong_ton=6,
                    nguong_toi_thieu=3,
                    mo_ta="Gấm dệt phượng hoàng sang trọng, đính kết thủ công cao cấp cho ngày trọng đại.",
                ),
                AoDaiProduct(
                    ma_sp="AD004",
                    ten_sp="Áo Dài Tơ Organza Trắng Ngọc Trai",
                    loai_sp="Áo dài cách tân",
                    chat_lieu="Tơ Organza",
                    kich_co="M",
                    mau_sac="Trắng ngọc",
                    mau_hex="#cfc6b8",
                    gia_ban=1350000,
                    so_luong_ton=15,
                    nguong_toi_thieu=5,
                    mo_ta="Phom 4 tà bay bổng, cổ tròn đính ngọc trai nhẹ nhàng, thanh lịch.",
                ),
                AoDaiProduct(
                    ma_sp="AD005",
                    ten_sp="Áo Dài Nhung The Xanh Cổ Vịt",
                    loai_sp="Áo dài dạ hội",
                    chat_lieu="Nhung mềm co giãn",
                    kich_co="L",
                    mau_sac="Xanh cổ vịt",
                    mau_hex="#145c63",
                    gia_ban=2350000,
                    so_luong_ton=2,
                    nguong_toi_thieu=4,
                    mo_ta="Chất nhung mịn sang trọng, tôn dáng, thích hợp cho sự kiện và trung niên.",
                ),
                AoDaiProduct(
                    ma_sp="AD006",
                    ten_sp="Áo Dài Nữ Sinh Lụa Thái Tuấn",
                    loai_sp="Áo dài truyền thống",
                    chat_lieu="Lụa Thái Tuấn",
                    kich_co="S",
                    mau_sac="Trắng tinh khôi",
                    mau_hex="#e6dfd3",
                    gia_ban=790000,
                    so_luong_ton=20,
                    nguong_toi_thieu=6,
                    mo_ta="Vải thoáng mát, ít nhăn, giữ phom đẹp suốt cả ngày dài.",
                ),
                AoDaiProduct(
                    ma_sp="AD007",
                    ten_sp="Áo Dài Lụa Thêu Hoa Đào Hồng Phấn",
                    loai_sp="Áo dài cách tân",
                    chat_lieu="Lụa tơ tằm",
                    kich_co="M",
                    mau_sac="Hồng phấn",
                    mau_hex="#d4728c",
                    gia_ban=1650000,
                    so_luong_ton=9,
                    nguong_toi_thieu=4,
                    mo_ta="Sắc hồng phấn dịu dàng, thêu hoa đào nổi bật cho dịp lễ Tết và du xuân.",
                ),
                AoDaiProduct(
                    ma_sp="AD008",
                    ten_sp="Áo Dài Gấm Hoàng Yến Vàng Đồng",
                    loai_sp="Áo dài dạ hội",
                    chat_lieu="Gấm cao cấp",
                    kich_co="XL",
                    mau_sac="Vàng đồng",
                    mau_hex="#b8862d",
                    gia_ban=2450000,
                    so_luong_ton=7,
                    nguong_toi_thieu=3,
                    mo_ta="Họa tiết dệt nổi sang trọng, đứng phom, phù hợp lễ cưới hỏi và sự kiện lớn.",
                ),
                AoDaiProduct(
                    ma_sp="AD009",
                    ten_sp="Áo Dài Voan Tơ Xanh Ngọc Bích",
                    loai_sp="Áo dài truyền thống",
                    chat_lieu="Voan tơ Nhật",
                    kich_co="L",
                    mau_sac="Xanh ngọc",
                    mau_hex="#2d7d76",
                    gia_ban=1280000,
                    so_luong_ton=11,
                    nguong_toi_thieu=4,
                    mo_ta="Chất voan tơ nhẹ bay, mát mẻ, họa tiết vẽ tay tinh tế.",
                ),
            ]
        )

    if not Customer.query.first():
        db.session.add_all(
            [
                Customer(
                    ma_kh="KH001",
                    ho_ten="Nguyễn Thị Lan",
                    so_dien_thoai="0912345678",
                    email="lan@example.com",
                    dia_chi="12 Lê Lợi, TP. Huế",
                ),
                Customer(
                    ma_kh="KH002",
                    ho_ten="Lê Hoàng Hà",
                    so_dien_thoai="0987654321",
                    email="ha@example.com",
                    dia_chi="45 Bạch Đằng, Hải Châu, Đà Nẵng",
                ),
            ]
        )

    seed_default_vouchers()
    db.session.commit()


def init_database():
    if app.config.get("_DB_INITIALIZED") or app.config.get("TESTING"):
        return
    ensure_sqlserver_database()
    with app.app_context():
        seed_data()
    app.config["_DB_INITIALIZED"] = True


@app.before_request
def _ensure_db_ready():
    if not app.config.get("_DB_INITIALIZED") and not app.config.get("TESTING"):
        init_database()



# =========================================================
# API QUAN LY LICH HEN THU DO
# =========================================================

TRANG_THAI_LICH_HEN = [
    "Đã đặt",
    "Đã thử",
    "Đã giao áo",
    "Đã hủy"
]


# Chuyen doi doi tuong lich hen thanh JSON
def lich_hen_to_dict(lich_hen):

    return {
        "ma_lich_hen": lich_hen.ma_lich_hen,
        "ma_kh": lich_hen.ma_kh,
        "ngay_thu_do": lich_hen.ngay_thu_do.isoformat(),
        "ngay_hen_giao_ao": (
            lich_hen.ngay_hen_giao_ao.isoformat()
            if lich_hen.ngay_hen_giao_ao else None
        ),
        "trang_thai": lich_hen.trang_thai,
        "ghi_chu": lich_hen.ghi_chu
    }


# Lay danh sach hoac loc lich hen theo ngay
@app.get("/api/appointments")
@permission_required("manage_customers")
def api_get_appointments():

    ngay_loc = request.args.get("date")

    try:

        if ngay_loc:

            ngay_thu_do = date.fromisoformat(ngay_loc)

            ket_qua, danh_sach = (
                dich_vu_lich_hen.loc_lich_hen_theo_ngay(
                    ngay_thu_do
                )
            )

            if not ket_qua:
                return jsonify({
                    "success": False,
                    "message": danh_sach
                }), 400

        else:

            danh_sach = (
                dich_vu_lich_hen.lay_danh_sach_lich_hen()
            )

        return jsonify({
            "success": True,
            "appointments": [
                lich_hen_to_dict(lich_hen)
                for lich_hen in danh_sach
            ]
        }), 200

    except ValueError:

        return jsonify({
            "success": False,
            "message": "Ngay loc khong dung dinh dang YYYY-MM-DD."
        }), 400

    except Exception as e:

        return jsonify({
            "success": False,
            "message": str(e)
        }), 500


# Tim lich hen theo ma
@app.get("/api/appointments/<string:ma_lich_hen>")
@permission_required("manage_customers")
def api_get_appointment(ma_lich_hen):

    try:

        ket_qua, lich_hen = (
            dich_vu_lich_hen.tim_lich_hen_theo_ma(
                ma_lich_hen
            )
        )

        if not ket_qua:
            return jsonify({
                "success": False,
                "message": lich_hen
            }), 404

        return jsonify({
            "success": True,
            "appointment": lich_hen_to_dict(lich_hen)
        }), 200

    except Exception as e:

        return jsonify({
            "success": False,
            "message": str(e)
        }), 500


# Khach hang dat lich thu do cong khai
@app.post("/api/public/appointments")
def api_public_create_appointment():

    try:
        data = request.get_json(silent=True) or {}

        ho_ten = str(data.get("ho_ten") or "").strip()
        so_dien_thoai = str(
            data.get("so_dien_thoai") or ""
        ).strip()
        email = str(data.get("email") or "").strip()
        ngay_thu_do_text = str(
            data.get("ngay_thu_do") or ""
        ).strip()
        ghi_chu = str(data.get("ghi_chu") or "").strip()

        # 1. Kiem tra thong tin bat buoc
        if not ho_ten or not so_dien_thoai or not ngay_thu_do_text:
            return jsonify({
                "success": False,
                "message": "Vui lòng nhập họ tên, số điện thoại và ngày thử đồ."
            }), 400

        if len(ho_ten) > 120:
            return jsonify({
                "success": False,
                "message": "Họ tên không được vượt quá 120 ký tự."
            }), 400

        # 2. Kiem tra so dien thoai
        if (
            len(so_dien_thoai) != 10
            or not so_dien_thoai.isdigit()
            or not so_dien_thoai.startswith(("03", "05", "07", "08", "09"))
        ):
            return jsonify({
                "success": False,
                "message": "Số điện thoại không hợp lệ."
            }), 400

        # 3. Kiem tra email
        if email:
            if len(email) > 120 or "@" not in email or "." not in email.split("@")[-1]:
                return jsonify({
                    "success": False,
                    "message": "Email không hợp lệ."
                }), 400

        # 4. Kiem tra ngay thu do
        ngay_thu_do = date.fromisoformat(ngay_thu_do_text)

        if ngay_thu_do < date.today():
            return jsonify({
                "success": False,
                "message": "Ngày thử đồ không được ở trong quá khứ."
            }), 400

        if len(ghi_chu) > 500:
            return jsonify({
                "success": False,
                "message": "Ghi chú không được vượt quá 500 ký tự."
            }), 400

        # 5. Tim khach hang theo so dien thoai
        khach_hang = Customer.query.filter_by(
            so_dien_thoai=so_dien_thoai
        ).first()

        khach_hang_moi = False

        # 6. Neu chua co thi tao khach hang moi
        if khach_hang is None:
            ma_kh = generate_code(
                "KH",
                Customer,
                "ma_kh"
            )

            khach_hang = Customer(
                ma_kh=ma_kh,
                ho_ten=ho_ten,
                so_dien_thoai=so_dien_thoai,
                email=email or None,
                dia_chi=None
            )

            db.session.add(khach_hang)
            db.session.commit()

            khach_hang_moi = True

        # 7. Tao ma lich hen rieng
        ma_lich_hen = datetime.utcnow().strftime(
            "LH%y%m%d%H%M%S%f"
        )

        # 8. Tao lich hen cho khach hang
        lich_hen = LichHen(
            ma_lich_hen=ma_lich_hen,
            ma_kh=khach_hang.ma_kh,
            ngay_thu_do=ngay_thu_do,
            ngay_hen_giao_ao=None,
            trang_thai="Đã đặt",
            ghi_chu=ghi_chu or None
        )

        ket_qua, thong_bao = (
            dich_vu_lich_hen.them_lich_hen(lich_hen)
        )

        if not ket_qua:
            return jsonify({
                "success": False,
                "message": thong_bao
            }), 400

        return jsonify({
            "success": True,
            "message": "Đặt lịch thử áo dài thành công!",
            "customer_created": khach_hang_moi,
            "customer": {
                "ma_kh": khach_hang.ma_kh,
                "ho_ten": khach_hang.ho_ten,
                "so_dien_thoai": khach_hang.so_dien_thoai
            },
            "appointment": lich_hen_to_dict(lich_hen)
        }), 201

    except ValueError:
        db.session.rollback()
        return jsonify({
            "success": False,
            "message": "Ngày tháng không hợp lệ. Vui lòng chọn ngày hợp lệ."
        }), 400

    except Exception as e:
        db.session.rollback()
        return jsonify({
            "success": False,
            "message": "Không thể đặt lịch: " + str(e)
        }), 500

# Tao lich hen moi
@app.post("/api/appointments")
@permission_required("manage_customers")
def api_create_appointment():

    try:

        data = request.get_json(silent=True) or {}

        ma_lich_hen = str(
            data.get("ma_lich_hen") or ""
        ).strip().upper()

        ma_kh = str(
            data.get("ma_kh") or ""
        ).strip().upper()

        ngay_thu_do_text = data.get("ngay_thu_do")

        ngay_giao_text = data.get("ngay_hen_giao_ao")

        trang_thai = (
            data.get("trang_thai") or "Đã đặt"
        ).strip()

        ghi_chu = data.get("ghi_chu")

        if not ma_lich_hen or not ma_kh or not ngay_thu_do_text:
            return jsonify({
                "success": False,
                "message": "Vui lòng nhập mã lịch hẹn, mã khách hàng và ngày thử đồ."
            }), 400

        if trang_thai not in TRANG_THAI_LICH_HEN:
            return jsonify({
                "success": False,
                "message": "Trạng thái lịch hẹn không hợp lệ."
            }), 400

        ngay_thu_do = date.fromisoformat(
            ngay_thu_do_text
        )

        ngay_hen_giao_ao = (
            date.fromisoformat(ngay_giao_text)
            if ngay_giao_text else None
        )

        lich_hen_cu = (
            dich_vu_lich_hen.tim_lich_hen_theo_ma(
                ma_lich_hen
            )
        )

        if lich_hen_cu[0]:
            return jsonify({
                "success": False,
                "message": "Mã lịch hẹn đã tồn tại."
            }), 409

        lich_hen = LichHen(
            ma_lich_hen=ma_lich_hen,
            ma_kh=ma_kh,
            ngay_thu_do=ngay_thu_do,
            ngay_hen_giao_ao=ngay_hen_giao_ao,
            trang_thai=trang_thai,
            ghi_chu=ghi_chu
        )

        ket_qua, thong_bao = (
            dich_vu_lich_hen.them_lich_hen(lich_hen)
        )

        if not ket_qua:
            return jsonify({
                "success": False,
                "message": thong_bao
            }), 400

        return jsonify({
            "success": True,
            "message": thong_bao,
            "appointment": lich_hen_to_dict(lich_hen)
        }), 201

    except ValueError:

        return jsonify({
            "success": False,
            "message": "Ngày tháng không hợp lệ. Vui lòng dùng YYYY-MM-DD."
        }), 400

    except Exception as e:

        return jsonify({
            "success": False,
            "message": str(e)
        }), 500


# Cap nhat thong tin lich hen
@app.put("/api/appointments/<string:ma_lich_hen>")
@permission_required("manage_customers")
def api_update_appointment(ma_lich_hen):

    try:

        data = request.get_json(silent=True) or {}

        ket_qua, lich_hen_cu = (
            dich_vu_lich_hen.tim_lich_hen_theo_ma(
                ma_lich_hen
            )
        )

        if not ket_qua:
            return jsonify({
                "success": False,
                "message": lich_hen_cu
            }), 404

        ma_kh = str(
            data.get("ma_kh", lich_hen_cu.ma_kh)
        ).strip().upper()

        ngay_thu_do = date.fromisoformat(
            data.get(
                "ngay_thu_do",
                lich_hen_cu.ngay_thu_do.isoformat()
            )
        )

        ngay_giao_text = data.get(
            "ngay_hen_giao_ao",
            (
                lich_hen_cu.ngay_hen_giao_ao.isoformat()
                if lich_hen_cu.ngay_hen_giao_ao else None
            )
        )

        ngay_hen_giao_ao = (
            date.fromisoformat(ngay_giao_text)
            if ngay_giao_text else None
        )

        trang_thai = data.get(
            "trang_thai",
            lich_hen_cu.trang_thai
        )

        if trang_thai not in TRANG_THAI_LICH_HEN:
            return jsonify({
                "success": False,
                "message": "Trạng thái lịch hẹn không hợp lệ."
            }), 400

        lich_hen_moi = LichHen(
            ma_lich_hen=ma_lich_hen,
            ma_kh=ma_kh,
            ngay_thu_do=ngay_thu_do,
            ngay_hen_giao_ao=ngay_hen_giao_ao,
            trang_thai=trang_thai,
            ghi_chu=data.get("ghi_chu", lich_hen_cu.ghi_chu)
        )

        ket_qua, thong_bao = (
            dich_vu_lich_hen.cap_nhat_lich_hen(
                lich_hen_moi
            )
        )

        if not ket_qua:
            return jsonify({
                "success": False,
                "message": thong_bao
            }), 400

        return jsonify({
            "success": True,
            "message": thong_bao,
            "appointment": lich_hen_to_dict(lich_hen_moi)
        }), 200

    except ValueError:

        return jsonify({
            "success": False,
            "message": "Ngày tháng không hợp lệ."
        }), 400

    except Exception as e:

        return jsonify({
            "success": False,
            "message": str(e)
        }), 500


# Xoa lich hen
@app.delete("/api/appointments/<string:ma_lich_hen>")
@permission_required("manage_customers")
def api_delete_appointment(ma_lich_hen):

    try:

        ket_qua, thong_bao = (
            dich_vu_lich_hen.xoa_lich_hen(
                ma_lich_hen
            )
        )

        if not ket_qua:
            return jsonify({
                "success": False,
                "message": thong_bao
            }), 404

        return jsonify({
            "success": True,
            "message": thong_bao
        }), 200

    except Exception as e:

        return jsonify({
            "success": False,
            "message": str(e)
        }), 500


# Cap nhat trang thai lich hen
@app.put("/api/appointments/<string:ma_lich_hen>/status")
@permission_required("manage_customers")
def api_update_appointment_status(ma_lich_hen):

    try:

        data = request.get_json(silent=True) or {}

        trang_thai = data.get("trang_thai")

        ket_qua, thong_bao = (
            dich_vu_lich_hen.cap_nhat_trang_thai(
                ma_lich_hen,
                trang_thai
            )
        )

        if not ket_qua:
            return jsonify({
                "success": False,
                "message": thong_bao
            }), 400

        return jsonify({
            "success": True,
            "message": thong_bao
        }), 200

    except Exception as e:

        return jsonify({
            "success": False,
            "message": str(e)
        }), 500

if __name__ == "__main__":
    init_database()
    port = int(os.environ.get("PORT", 5000))
    app.run(
        host="0.0.0.0",
        port=port,
        debug=os.environ.get("FLASK_DEBUG", "false").lower() == "true",
    )
