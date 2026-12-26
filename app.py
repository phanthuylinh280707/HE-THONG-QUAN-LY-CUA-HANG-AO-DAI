import importlib.util
import os
import subprocess
import sys


def _ensure_project_venv() -> None:
    """Tự động chuyển sang Python trong venv/.venv nếu chạy `python app.py` bằng Python hệ thống."""
    if __name__ != "__main__" or os.environ.get("AODAI_SKIP_VENV_REEXEC") == "1":
        return
    if sys.prefix != getattr(sys, "base_prefix", sys.prefix):
        return
    base_dir = os.path.dirname(os.path.abspath(__file__))
    rel_python = (
        os.path.join("Scripts", "python.exe")
        if os.name == "nt"
        else os.path.join("bin", "python")
    )
    for venv_name in ("venv", ".venv"):
        candidate = os.path.join(base_dir, venv_name, rel_python)
        if os.path.isfile(candidate) and os.path.normcase(
            os.path.abspath(candidate)
        ) != os.path.normcase(os.path.abspath(sys.executable)):
            print(
                f"[Venv] Tự động dùng môi trường ảo dự án: {candidate}",
                flush=True,
            )
            env = os.environ.copy()
            env["AODAI_SKIP_VENV_REEXEC"] = "1"
            try:
                proc = subprocess.run(
                    [candidate, os.path.abspath(__file__), *sys.argv[1:]],
                    env=env,
                )
                raise SystemExit(proc.returncode)
            except KeyboardInterrupt:
                raise SystemExit(0)


_ensure_project_venv()

from datetime import date, datetime, timedelta, timezone
from functools import wraps
from urllib.parse import parse_qsl, quote_plus, urlencode, urlsplit, urlunsplit
from appointment import LichHen
from appointment_repository import KhoLichHen
from appointment_service import DichVuLichHen
from customer import KhachHang
from customer_service import DichVuKhachHang
from sqlalchemy.exc import IntegrityError
from stock_log_service import ghi_nhan_bien_dong_kho
from revenue_service import (
    get_channel_breakdown,
    get_persisted_revenue_rows,
    get_top_selling_products,
    sync_revenue_summaries,
)
from account_security_blueprint import create_account_security_blueprint
from security.last_login_tracker import LastLoginTracker
from routes.inventory import inventory_bp
from routes.banners import banners_bp, seed_default_banners

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from flask import Flask, jsonify, render_template, request, session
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
    HeroBanner,
    Order,
    OrderItem,
    OrderStatusHistory,
    ProductReview,
    StockReceipt,
    StockLog,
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


def _resolve_sqlite_uri(raw_uri: str) -> str:
    """Chuẩn hóa đường dẫn SQLite tương đối về thư mục instance/ cố định để không bao giờ thất lạc đơn hàng."""
    if raw_uri in ("sqlite://", "sqlite:///:memory:"):
        return raw_uri
    prefix = "sqlite:///"
    if raw_uri.startswith(prefix):
        rel_path = raw_uri[len(prefix):]
        if rel_path and not os.path.isabs(rel_path) and not (len(rel_path) >= 2 and rel_path[1] == ":"):
            base_dir = os.path.dirname(os.path.abspath(__file__))
            instance_dir = os.path.join(base_dir, "instance")
            os.makedirs(instance_dir, exist_ok=True)
            abs_path = os.path.join(instance_dir, os.path.basename(rel_path)).replace("\\", "/")
            return f"sqlite:///{abs_path}"
    return raw_uri
def _sanitize_database_url(raw_url: str) -> str:
    """Làm sạch DATABASE_URL copy từ Neon / Supabase / Render."""
    url = (raw_url or "").strip()
    if url.lower().startswith("psql "):
        url = url[5:].strip()
    if (url.startswith("'") and url.endswith("'")) or (
        url.startswith('"') and url.endswith('"')
    ):
        url = url[1:-1].strip()
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]

    # Loại bỏ tham số channel_binding mà một số bản psycopg2/libpq trên Render không hỗ trợ
    if url.startswith("postgresql"):
        parts = urlsplit(url)
        query_items = [
            (k, v)
            for k, v in parse_qsl(parts.query, keep_blank_values=True)
            if k.lower() != "channel_binding"
        ]
        url = urlunsplit(
            (parts.scheme, parts.netloc, parts.path, urlencode(query_items), parts.fragment)
        )

        # Tự động chọn driver PostgreSQL khả dụng trong môi trường hiện tại (tương thích SQLAlchemy 2.0/2.1)
        has_psycopg2 = importlib.util.find_spec("psycopg2") is not None
        has_psycopg = importlib.util.find_spec("psycopg") is not None
        if url.startswith("postgresql://"):
            if has_psycopg:
                url = "postgresql+psycopg://" + url[len("postgresql://"):]
            elif has_psycopg2:
                url = "postgresql+psycopg2://" + url[len("postgresql://"):]
        elif url.startswith("postgresql+psycopg://") and not has_psycopg and has_psycopg2:
            url = "postgresql+psycopg2://" + url[len("postgresql+psycopg://"):]
        elif url.startswith("postgresql+psycopg2://") and not has_psycopg2 and has_psycopg:
            url = "postgresql+psycopg://" + url[len("postgresql+psycopg2://"):]
    return url


def _describe_database_target(uri: str) -> str:
    """Trả về tên nguồn DB đã che thông tin nhạy cảm để hiển thị khi khởi động."""
    if uri.startswith("postgresql"):
        host = urlsplit(uri).hostname or "cloud-postgres"
        return f"PostgreSQL Cloud ({host})"
    if uri.startswith("mssql+pyodbc"):
        server = os.environ.get("SQL_SERVER", r".\SQLEXPRESS").strip()
        db_name = os.environ.get("SQL_DATABASE", "QuanLyCuaHangAoDai").strip()
        return f"SQL Server ({server} / {db_name})"
    return f"SQLite ({uri})"


def build_database_uri() -> str:
    # 1. Ưu tiên biến DATABASE_URL nếu được cấu hình (PostgreSQL Cloud: Neon / Supabase / Render)
    direct_url = _sanitize_database_url(os.environ.get("DATABASE_URL", ""))
    if direct_url:
        if direct_url.startswith("postgres://"):
            direct_url = "postgresql://" + direct_url[len("postgres://"):]
        if direct_url.startswith("sqlite:///"):
            return _resolve_sqlite_uri(direct_url)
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
    return _resolve_sqlite_uri("sqlite:///quan_ly_cua_hang_ao_dai_v2.db")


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
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"pool_pre_ping": True, "pool_recycle": 280}
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

_db_uri = app.config["SQLALCHEMY_DATABASE_URI"]
if (
    _db_uri.startswith("postgresql")
    and importlib.util.find_spec("psycopg") is None
    and importlib.util.find_spec("psycopg2") is None
):
    raise RuntimeError(
        "Thiếu driver PostgreSQL (psycopg / psycopg2). "
        "Hãy chạy bằng môi trường ảo `.\\venv\\Scripts\\python.exe app.py` "
        "hoặc cài thư viện bằng `pip install -r requirements.txt`."
    )

db.init_app(app)
def _get_security_db_conn():
    return db.engine.raw_connection()


app.register_blueprint(create_account_security_blueprint(_get_security_db_conn))
login_manager = LoginManager()
login_manager.init_app(app)

app.register_blueprint(store_bp)
app.register_blueprint(inventory_bp)
app.register_blueprint(banners_bp)

# Khoi tao dich vu quan ly lich hen
kho_lich_hen = KhoLichHen()
dich_vu_lich_hen = DichVuLichHen(kho_lich_hen)

try:
    from them_anh_ao_dai import register_image_routes

    register_image_routes(app)
except ImportError:
    pass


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
    stamp = datetime.now(timezone.utc).strftime("%y%m%d")
    base_count = model.query.count() + 1
    while True:
        candidate = f"{prefix}{stamp}{base_count:03d}"
        exists = model.query.filter(getattr(model, column_name) == candidate).first()
        if not exists:
            return candidate
        base_count += 1
def ghi_nhan_lich_su_don_hang(
    order,
    trang_thai_cu,
    trang_thai_moi,
    nguoi_thuc_hien=None,
    ghi_chu="",
):
    user_id = (
        current_user.id
        if getattr(current_user, "is_authenticated", False)
        else None
    )

    vai_tro = (
        getattr(current_user, "role", "customer")
        if getattr(current_user, "is_authenticated", False)
        else "customer"
    )

    if nguoi_thuc_hien is not None and not isinstance(nguoi_thuc_hien, str):
        nguoi_thuc_hien = (
            getattr(nguoi_thuc_hien, "full_name", None)
            or getattr(nguoi_thuc_hien, "username", None)
        )

    ten_nguoi_thuc_hien = (
        nguoi_thuc_hien
        or (
            getattr(current_user, "full_name", None)
            or getattr(current_user, "username", None)
            if getattr(current_user, "is_authenticated", False)
            else None
        )
        or "Khách hàng"
    )

    history = OrderStatusHistory(
        order_id=order.id,
        trang_thai_cu=trang_thai_cu,
        trang_thai_moi=trang_thai_moi,
        user_id=user_id,
        nguoi_thuc_hien=ten_nguoi_thuc_hien,
        vai_tro=vai_tro,
        ghi_chu=ghi_chu,
    )

    db.session.add(history)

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
    chat_lieu = (request.args.get("chat_lieu") or "").strip()
    mau_sac = (request.args.get("mau_sac") or "").strip()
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
    if chat_lieu and chat_lieu != "Tất cả":
        query = query.filter(AoDaiProduct.chat_lieu == chat_lieu)
    if mau_sac and mau_sac != "Tất cả":
        query = query.filter(AoDaiProduct.mau_sac == mau_sac)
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
    all_materials = sorted(
        {
            row[0]
            for row in db.session.query(AoDaiProduct.chat_lieu)
            .filter(AoDaiProduct.trang_thai == "Đang kinh doanh")
            .distinct()
            .all()
            if row[0]
        }
    )
    all_colors = sorted(
        {
            row[0]
            for row in db.session.query(AoDaiProduct.mau_sac)
            .filter(AoDaiProduct.trang_thai == "Đang kinh doanh")
            .distinct()
            .all()
            if row[0]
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

    # Tính điểm sao trung bình & số lượt đánh giá
    review_rows = (
        db.session.query(
            ProductReview.product_id,
            db.func.avg(ProductReview.so_sao),
            db.func.count(ProductReview.id),
        )
        .group_by(ProductReview.product_id)
        .all()
    )
    review_map = {
        pid: (round(float(avg_s or 0), 1), int(cnt or 0))
        for pid, avg_s, cnt in review_rows
    }

    def serialize_store_product(p):
        d = p.to_dict()
        d["da_ban"] = sold_map.get(p.id, 0)
        avg_s, cnt = review_map.get(p.id, (0.0, 0))
        d["avg_rating"] = avg_s
        d["review_count"] = cnt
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
            "materials": all_materials,
            "colors": all_colors,
            "vouchers": [v.to_dict() for v in get_active_vouchers()],
        }
    )


@app.get("/api/store/products/<int:prod_id>/reviews")
def api_get_product_reviews(prod_id):
    prod = db.session.get(AoDaiProduct, prod_id)
    if not prod:
        return jsonify({"success": False, "message": "Không tìm thấy sản phẩm."}), 404

    reviews = (
        ProductReview.query.filter_by(product_id=prod_id)
        .order_by(ProductReview.id.desc())
        .all()
    )
    count = len(reviews)
    avg_rating = round(sum(r.so_sao for r in reviews) / count, 1) if count else 0.0
    return jsonify(
        {
            "success": True,
            "product_id": prod_id,
            "avg_rating": avg_rating,
            "review_count": count,
            "reviews": [r.to_dict() for r in reviews],
        }
    )


@app.post("/api/store/products/<int:prod_id>/reviews")
def api_create_product_review(prod_id):
    prod = db.session.get(AoDaiProduct, prod_id)
    if not prod:
        return jsonify({"success": False, "message": "Không tìm thấy sản phẩm."}), 404

    data = json_body()
    ten_khach = (data.get("ten_khach") or "").strip()
    so_sao = parse_int(data.get("so_sao"))
    binh_luan = (data.get("binh_luan") or "").strip()

    if not ten_khach:
        return jsonify({"success": False, "message": "Vui lòng nhập tên của bạn."}), 400
    if so_sao is None or so_sao < 1 or so_sao > 5:
        return jsonify({"success": False, "message": "Số sao đánh giá phải từ 1 đến 5."}), 400
    if len(binh_luan) > 500:
        return jsonify({"success": False, "message": "Bình luận tối đa 500 ký tự."}), 400

    review = ProductReview(
        product_id=prod_id,
        ten_khach=ten_khach,
        so_sao=so_sao,
        binh_luan=binh_luan,
    )
    db.session.add(review)
    db.session.commit()

    all_reviews = (
        ProductReview.query.filter_by(product_id=prod_id)
        .order_by(ProductReview.id.desc())
        .all()
    )
    count = len(all_reviews)
    avg_rating = round(sum(r.so_sao for r in all_reviews) / count, 1) if count else 0.0
    return jsonify(
        {
            "success": True,
            "message": "Cảm ơn bạn đã gửi đánh giá!",
            "review": review.to_dict(),
            "avg_rating": avg_rating,
            "review_count": count,
        }
    ), 201


# Các route /api/store/vouchers, /api/store/voucher, /api/store/cart/sync,
# /api/store/checkout và /api/admin/vouchers được đăng ký qua Blueprint routes/store.py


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


@app.post("/api/store/orders/<string:ma_don_hang>/cancel")
def api_store_cancel_order(ma_don_hang):
    """Cho khách hàng tự hủy đơn ở trang Tra cứu khi đơn vẫn đang 'Chờ xác nhận' và hoàn kho."""
    code = (ma_don_hang or "").strip()
    order = Order.query.filter(Order.ma_don_hang.ilike(code)).first()
    if not order:
        return jsonify({"success": False, "message": "Không tìm thấy đơn hàng."}), 404

    data = json_body()
    phone = (data.get("so_dien_thoai") or "").strip()
    if phone and phone != (order.so_dien_thoai_nhan or "").strip():
        return jsonify({"success": False, "message": "Số điện thoại xác nhận không khớp với đơn hàng."}), 403

    if order.trang_thai != "Chờ xác nhận":
        return jsonify(
            {
                "success": False,
                "message": "Chỉ có thể hủy đơn hàng khi đang ở trạng thái 'Chờ xác nhận'.",
            }
        ), 400

    for item in order.items:
        if item.san_pham:
            ton_truoc = item.san_pham.so_luong_ton
            item.san_pham.so_luong_ton += item.so_luong
            db.session.add(
                StockLog(
                    product_id=item.san_pham.id,
                    ma_sp=item.san_pham.ma_sp,
                    ten_sp=item.san_pham.ten_sp,
                    kich_co=item.san_pham.kich_co,
                    mau_sac=item.san_pham.mau_sac,
                    loai_bien_dong="HOAN_KHO_HUY_DON",
                    so_luong_thay_doi=item.so_luong,
                    ton_truoc=ton_truoc,
                    ton_sau=item.san_pham.so_luong_ton,
                    ma_tham_chieu=order.ma_don_hang,
                    ghi_chu="Khách tự hủy đơn tại trang Tra cứu",
                    user_id=None,
                )
            )

    reason = (data.get("ly_do") or "").strip()


    old_status = order.trang_thai
    new_status = "Đã hủy"

    if old_status != new_status:
        order.trang_thai = new_status

        actor = (
            getattr(current_user, "full_name", None) or getattr(current_user, "username", None)
            if getattr(current_user, "is_authenticated", False)
            else "Khách hàng"
        )

        note_parts = ["Khách tự hủy đơn tại trang Tra cứu"]
        if reason:
            note_parts.append(f"Lý do: {reason}")

        order.ghi_chu = (
            f"{order.ghi_chu} | " if order.ghi_chu else ""
        ) + " - ".join(note_parts)

        ghi_nhan_lich_su_don_hang(
            order=order,
            trang_thai_cu=old_status,
            trang_thai_moi=new_status,
            nguoi_thuc_hien=actor,
            ghi_chu=" - ".join(note_parts),
        )

    db.session.flush()
    sync_revenue_summaries(commit=False)
    db.session.commit()

    return jsonify(
        {
            "success": True,
            "message": f"Đã hủy đơn hàng {order.ma_don_hang} và hoàn lại tồn kho.",
            "order": order.to_dict(),
        }
    )



# =========================================================
# AUTH ROUTES (QUẢN TRỊ)
# =========================================================

LOGIN_MAX_ATTEMPTS = 5
LOGIN_LOCK_SECONDS = 300
_LOGIN_FAIL_TRACKER: dict[str, dict] = {}


def _reset_login_fail_tracker():
    """Đặt lại bộ đếm số lần đăng nhập sai (dùng cho kiểm thử hoặc quản trị)."""
    _LOGIN_FAIL_TRACKER.clear()


def _get_login_lock_remaining(key: str, now_ts: float) -> int:
    entry = _LOGIN_FAIL_TRACKER.get(key)
    if not entry:
        return 0
    locked_until = float(entry.get("locked_until") or 0.0)
    if locked_until > now_ts:
        return max(1, int(locked_until - now_ts))
    if locked_until > 0:
        _LOGIN_FAIL_TRACKER.pop(key, None)
    return 0


def _record_login_failure(key: str, now_ts: float) -> int:
    entry = _LOGIN_FAIL_TRACKER.get(key) or {"count": 0, "locked_until": 0.0}
    entry["count"] = int(entry.get("count") or 0) + 1
    if entry["count"] >= LOGIN_MAX_ATTEMPTS:
        entry["locked_until"] = now_ts + LOGIN_LOCK_SECONDS
    _LOGIN_FAIL_TRACKER[key] = entry
    return entry["count"]


@app.post("/api/auth/login")
def api_login():
    data = json_body()
    username = (data.get("username") or "").strip().lower()
    password = data.get("password") or ""
    if not username or not password:
        return jsonify({"success": False, "message": "Vui lòng nhập tài khoản và mật khẩu."}), 400
    if len(username) > 50 or len(password) > 128:
        return jsonify({"success": False, "message": "Tài khoản hoặc mật khẩu vượt quá độ dài cho phép."}), 400

    now_ts = datetime.now(timezone.utc).timestamp()
    lock_key = f"{username}:{request.remote_addr or 'local'}"
    remaining_lock = _get_login_lock_remaining(lock_key, now_ts)
    if remaining_lock > 0:
        return (
            jsonify(
                {
                    "success": False,
                    "message": f"Bạn đã nhập sai quá {LOGIN_MAX_ATTEMPTS} lần. Vui lòng thử lại sau {remaining_lock} giây.",
                    "retry_after": remaining_lock,
                }
            ),
            429,
        )

    user = User.query.filter_by(username=username).first()
    if not user or not user.check_password(password):
        attempts = _record_login_failure(lock_key, now_ts)
        if attempts >= LOGIN_MAX_ATTEMPTS:
            return (
                jsonify(
                    {
                        "success": False,
                        "message": f"Tài khoản tạm khóa {LOGIN_LOCK_SECONDS // 60} phút do nhập sai quá nhiều lần.",
                        "retry_after": LOGIN_LOCK_SECONDS,
                    }
                ),
                429,
            )
        return jsonify({"success": False, "message": "Sai tài khoản hoặc mật khẩu."}), 401
    if not user.is_active_account:
        return jsonify({"success": False, "message": "Tài khoản đã bị khóa."}), 403

    _LOGIN_FAIL_TRACKER.pop(lock_key, None)
    login_user(user)
    user.last_login = datetime.now(timezone.utc).replace(tzinfo=None)
    db.session.commit()
    session["user_id"] = user.id
    session["username"] = user.username
    session["role"] = user.role
    return jsonify({"success": True, "message": "Đăng nhập thành công!", "user": user.to_dict()})


@app.post("/api/auth/logout")
@login_required
def api_logout():
    logged_out_user = getattr(current_user, "username", "")
    logout_user()
    session.clear()
    return jsonify(
        {
            "success": True,
            "message": "Đã đăng xuất an toàn.",
            "username": logged_out_user,
            "logged_out_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
        }
    )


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

    can_view_reports = current_user.has_permission("view_reports")
    alerts_objs = sorted(
        [p for p in products if p.can_canh_bao],
        key=lambda p: (p.so_luong_ton, -(p.nguong_toi_thieu - p.so_luong_ton)),
    )
    alerts = [p.to_dict() for p in alerts_objs]
    out_of_stock_count = sum(1 for p in alerts_objs if p.so_luong_ton <= 0)

    valid_orders = [o for o in orders if o.trang_thai != "Đã hủy"]
    completed_orders = [o for o in valid_orders if o.trang_thai == "Hoàn thành"]
    processing_orders = [o for o in valid_orders if o.trang_thai != "Hoàn thành"]
    cancelled_orders = [o for o in orders if o.trang_thai == "Đã hủy"]

    online_orders = [o for o in valid_orders if o.kenh_ban == "Online"]
    pos_orders = [o for o in valid_orders if o.kenh_ban != "Online"]
    pending_orders = sum(1 for o in orders if o.trang_thai == "Chờ xác nhận")

    kpi = {
        "total_products": len(products),
        "total_stock": sum(p.so_luong_ton for p in products),
        "low_stock_count": len(alerts),
        "out_of_stock_count": out_of_stock_count,
        "total_orders": len(orders),
        "valid_orders": len(valid_orders),
        "online_orders": len(online_orders),
        "pos_orders": len(pos_orders),
        "pending_orders": pending_orders,
        "completed_orders": len(completed_orders),
        "cancelled_orders": len(cancelled_orders),
        "total_customers": customers_count,
    }

    revenue_by_day = []
    revenue_by_month = []
    daily_history = []
    top_products = []

    if can_view_reports:
        sync_revenue_summaries(commit=True)
        daily_history = get_persisted_revenue_rows(group_by="day")
        revenue_by_month = get_persisted_revenue_rows(group_by="month")

        revenue = sum(float(o.thanh_toan or 0) for o in valid_orders)
        completed_revenue = sum(float(o.thanh_toan or 0) for o in completed_orders)
        processing_revenue = sum(float(o.thanh_toan or 0) for o in processing_orders)
        online_revenue = sum(float(o.thanh_toan or 0) for o in online_orders)
        pos_revenue = sum(float(o.thanh_toan or 0) for o in pos_orders)
        total_discount = sum(float(o.giam_gia or 0) for o in valid_orders)
        avg_order_value = round(revenue / len(valid_orders), 0) if valid_orders else 0.0
        inventory_value = sum(float(p.gia_ban or 0) * int(p.so_luong_ton or 0) for p in products)

        kpi.update(
            {
                "revenue": revenue,
                "completed_revenue": completed_revenue,
                "processing_revenue": processing_revenue,
                "online_revenue": online_revenue,
                "pos_revenue": pos_revenue,
                "total_discount": total_discount,
                "avg_order_value": avg_order_value,
                "inventory_value": inventory_value,
                "saved_days_count": len(daily_history),
                "saved_months_count": len(revenue_by_month),
            }
        )

        # Doanh thu 7 ngày gần nhất cho biểu đồ nhanh
        today = datetime.now(timezone.utc).date()
        day_buckets = {}
        for i in range(6, -1, -1):
            d = today - timedelta(days=i)
            key = d.strftime("%Y-%m-%d")
            day_buckets[key] = {"key": key, "label": d.strftime("%d/%m"), "revenue": 0.0, "orders": 0}
        for row in daily_history:
            k = row["period"]
            if k in day_buckets:
                day_buckets[k]["revenue"] = float(row["revenue"])
                day_buckets[k]["orders"] = int(row["order_count"])
        revenue_by_day = list(day_buckets.values())

        # Top 5 sản phẩm bán chạy nhất (không gồm đơn hủy)
        prod_stats = {}
        prod_stock_map = {p.id: p.so_luong_ton for p in products}
        for o in valid_orders:
            for item in o.items:
                entry = prod_stats.setdefault(
                    item.product_id,
                    {
                        "product_id": item.product_id,
                        "ma_sp": item.ma_sp,
                        "ten_sp": item.ten_sp,
                        "so_luong_ban": 0,
                        "doanh_thu": 0.0,
                        "so_luong_ton": prod_stock_map.get(item.product_id, 0),
                    },
                )
                entry["so_luong_ban"] += int(item.so_luong or 0)
                entry["doanh_thu"] += float(item.thanh_tien or 0)

        top_products = sorted(
            prod_stats.values(),
            key=lambda x: (x["so_luong_ban"], x["doanh_thu"]),
            reverse=True,
        )[:5]

    can_view_profit = (
        current_user.role == "admin" and current_user.has_permission("view_profit")
    )
    payload = {
        "success": True,
        "role": current_user.role,
        "can_view_reports": can_view_reports,
        "can_view_profit": can_view_profit,
        "storage_status": get_storage_persistence_status(),
        "kpi": kpi,
        "revenue_by_day": revenue_by_day,
        "daily_history": daily_history,
        "revenue_by_month": revenue_by_month,
        "top_products": top_products,
        "alerts": alerts,
    }
    if can_view_profit:
        profit_report = _compute_profit_report()
        profit_summary = profit_report["summary"]
        kpi.update(
            {
                "estimated_cost": profit_summary["total_cost"],
                "estimated_profit": profit_summary["profit"],
                "completed_profit": profit_summary["completed_profit"],
                "profit_margin": profit_summary["profit_margin"],
                "products_without_cost": profit_summary["products_without_cost"],
            }
        )
        payload["profit_summary"] = profit_summary
        payload["profit_by_product"] = profit_report["by_product"]
    return jsonify(payload)


def get_storage_persistence_status() -> dict:
    """Cho biết trạng thái lưu trữ Database & ảnh hiện tại (vĩnh viễn hay tạm thời trên Render SQLite)."""
    uri = (app.config.get("SQLALCHEMY_DATABASE_URI") or "").strip()
    if uri.startswith("postgresql"):
        dialect = "postgresql"
        db_label = "PostgreSQL Cloud"
        is_ephemeral_cloud = False
        is_persistent = True
        message = (
            "Đang lưu vĩnh viễn trên PostgreSQL Cloud; mọi sản phẩm mới và ảnh tải lên được lưu trực tiếp vào DB."
        )
    elif uri.startswith("mssql+pyodbc"):
        dialect = "mssql"
        db_label = "SQL Server"
        is_ephemeral_cloud = False
        is_persistent = True
        message = (
            "Đang lưu bền vững trên SQL Server; mọi sản phẩm mới và ảnh tải lên được lưu trực tiếp vào DB."
        )
    else:
        dialect = "sqlite"
        is_ephemeral_cloud = os.name != "nt" and not bool(app.config.get("TESTING"))
        db_label = "SQLite (Cloud tạm thời)" if is_ephemeral_cloud else "SQLite (Cục bộ)"
        is_persistent = not is_ephemeral_cloud
        if is_ephemeral_cloud:
            message = (
                "Cảnh báo: Server Cloud đang dùng SQLite trên ổ đĩa tạm thời nên sản phẩm mới thêm sẽ bị xóa khi Render restart. "
                "Hãy gắn biến môi trường DATABASE_URL = PostgreSQL (Neon / Supabase) trên Render Dashboard để lưu vĩnh viễn 100%."
            )
        else:
            message = (
                "Đang lưu sản phẩm & ảnh trực tiếp trong file SQLite cục bộ trên máy; dữ liệu không bị mất khi tắt/mở lại."
            )

    from routes.inventory import _should_use_inline_db_images

    images_in_db = bool(_should_use_inline_db_images())
    return {
        "dialect": dialect,
        "db_label": db_label,
        "is_persistent": is_persistent,
        "is_ephemeral_cloud": is_ephemeral_cloud,
        "images_in_db": images_in_db,
        "image_mode_label": "Database (Data URL vĩnh viễn)" if images_in_db else "Thư mục static/images",
        "message": message,
    }


@app.get("/api/system/storage-status")
@login_required
def api_system_storage_status():
    """Trả về trạng thái lưu trữ Database và hình ảnh hiện tại."""
    return jsonify({"success": True, **get_storage_persistence_status()})


# =========================================================
# REVENUE & TOP PRODUCTS ANALYTICS APIs
# =========================================================

def _parse_query_date(raw_val: str | None):
    if not raw_val:
        return None
    val = raw_val.strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(val, fmt).date()
        except ValueError:
            continue
    return None


@app.get("/api/reports/revenue")
@permission_required("view_reports")
def api_reports_revenue():
    """Thống kê doanh thu theo ngày ('day') hoặc tháng ('month') đã lưu trữ vĩnh viễn trong DB."""
    group_by = (request.args.get("group_by") or "day").strip().lower()
    if group_by not in ("day", "month"):
        return jsonify(
            {"success": False, "message": "Tham số group_by chỉ hỗ trợ 'day' hoặc 'month'."}
        ), 400

    from_date = _parse_query_date(request.args.get("from_date"))
    to_date = _parse_query_date(request.args.get("to_date"))
    only_completed = (request.args.get("only_completed") or "").strip().lower() == "true"

    items = get_persisted_revenue_rows(
        group_by=group_by,
        from_date=from_date,
        to_date=to_date,
        only_completed=only_completed,
    )
    total_revenue = round(sum(float(item["revenue"]) for item in items), 2)
    total_orders = sum(int(item["order_count"]) for item in items)
    return jsonify(
        {
            "success": True,
            "group_by": group_by,
            "total_orders": total_orders,
            "total_revenue": total_revenue,
            "data": items,
        }
    )


@app.get("/api/reports/channels")
@permission_required("view_reports")
def api_reports_channels():
    """Thống kê doanh thu theo kênh bán: Online vs Tại quầy (tất cả đơn không bị hủy)."""
    from_date = _parse_query_date(request.args.get("from_date"))
    to_date = _parse_query_date(request.args.get("to_date"))
    only_completed = (request.args.get("only_completed") or "").strip().lower() == "true"

    result = get_channel_breakdown(
        from_date=from_date,
        to_date=to_date,
        only_completed=only_completed,
    )
    return jsonify({"success": True, "data": result})


def _compute_profit_report(from_date=None, to_date=None, only_completed=False):
    """Tính báo cáo doanh thu, giá vốn ước tính và lợi nhuận (chỉ dành cho Admin)."""
    products = AoDaiProduct.query.all()
    product_map = {p.id: p for p in products}

    receipt_totals = {}
    for rec in StockReceipt.query.all():
        qty = int(rec.so_luong_nhap or 0)
        if qty <= 0:
            continue
        entry = receipt_totals.setdefault(rec.product_id, {"qty": 0, "total": 0.0})
        entry["qty"] += qty
        entry["total"] += float(rec.tong_tien or 0)

    cost_map = {}
    for p in products:
        raw_cost = float(p.gia_nhap or 0)
        if raw_cost > 0:
            cost_map[p.id] = (raw_cost, "gia_nhap")
        else:
            rec_info = receipt_totals.get(p.id)
            if rec_info and rec_info["qty"] > 0:
                cost_map[p.id] = (rec_info["total"] / rec_info["qty"], "stock_receipt_avg")
            else:
                cost_map[p.id] = (0.0, "missing")

    order_query = Order.query.filter(Order.trang_thai != "Đã hủy")
    if only_completed:
        order_query = order_query.filter(Order.trang_thai == "Hoàn thành")
    if from_date is not None:
        order_query = order_query.filter(
            Order.ngay_dat >= datetime.combine(from_date, datetime.min.time())
        )
    if to_date is not None:
        order_query = order_query.filter(
            Order.ngay_dat < datetime.combine(to_date + timedelta(days=1), datetime.min.time())
        )
    orders = order_query.all()

    order_ids = [o.id for o in orders]
    items_by_order = {}
    if order_ids:
        for it in OrderItem.query.filter(OrderItem.order_id.in_(order_ids)).all():
            items_by_order.setdefault(it.order_id, []).append(it)

    revenue = 0.0
    total_discount = 0.0
    total_cost = 0.0
    completed_revenue = 0.0
    completed_cost = 0.0
    completed_order_count = 0
    by_product_map = {}

    for o in orders:
        o_rev = float(o.thanh_toan or 0)
        o_discount = float(o.giam_gia or 0)
        revenue += o_rev
        total_discount += o_discount

        o_cost = 0.0
        for it in items_by_order.get(o.id, []):
            qty = int(it.so_luong or 0)
            if qty <= 0:
                continue
            unit_cost, cost_source = cost_map.get(it.product_id, (0.0, "missing"))
            line_cost = unit_cost * qty
            line_rev = float(
                it.thanh_tien
                if it.thanh_tien is not None
                else float(it.don_gia or 0) * qty
            )
            o_cost += line_cost

            prod = product_map.get(it.product_id)
            row = by_product_map.setdefault(
                it.product_id,
                {
                    "product_id": it.product_id,
                    "ma_sp": prod.ma_sp if prod else f"SP{it.product_id}",
                    "ten_sp": prod.ten_sp if prod else "Sản phẩm đã xóa",
                    "so_luong": 0,
                    "doanh_thu": 0.0,
                    "gia_von": 0.0,
                    "don_gia_von": round(unit_cost, 2),
                    "has_cost": unit_cost > 0,
                    "cost_source": cost_source,
                },
            )
            row["so_luong"] += qty
            row["doanh_thu"] += line_rev
            row["gia_von"] += line_cost

        total_cost += o_cost
        if o.trang_thai == "Hoàn thành":
            completed_order_count += 1
            completed_revenue += o_rev
            completed_cost += o_cost

    revenue = round(revenue, 2)
    total_discount = round(total_discount, 2)
    total_cost = round(total_cost, 2)
    profit = round(revenue - total_cost, 2)
    completed_revenue = round(completed_revenue, 2)
    completed_cost = round(completed_cost, 2)
    completed_profit = round(completed_revenue - completed_cost, 2)
    profit_margin = round((profit / revenue) * 100, 1) if revenue > 0 else 0.0

    by_product = []
    for row in by_product_map.values():
        row_rev = round(row["doanh_thu"], 2)
        row_cost = round(row["gia_von"], 2)
        row_profit = round(row_rev - row_cost, 2)
        row_margin = round((row_profit / row_rev) * 100, 1) if row_rev > 0 else 0.0
        by_product.append(
            {
                **row,
                "doanh_thu": row_rev,
                "gia_von": row_cost,
                "loi_nhuan": row_profit,
                "bien_loi_nhuan": row_margin,
            }
        )

    by_product.sort(key=lambda item: (-item["loi_nhuan"], -item["doanh_thu"]))
    products_without_cost = sum(1 for item in by_product if not item["has_cost"])

    return {
        "summary": {
            "revenue": revenue,
            "completed_revenue": completed_revenue,
            "total_cost": total_cost,
            "completed_cost": completed_cost,
            "profit": profit,
            "completed_profit": completed_profit,
            "profit_margin": profit_margin,
            "total_discount": total_discount,
            "order_count": len(orders),
            "completed_order_count": completed_order_count,
            "products_without_cost": products_without_cost,
        },
        "by_product": by_product,
    }


@app.get("/api/reports/profit")
@permission_required("view_profit")
def api_reports_profit():
    """Báo cáo lợi nhuận ước tính — chỉ tài khoản Admin mới được phép xem."""
    if current_user.role != "admin":
        return jsonify({"success": False, "message": "Chỉ Admin mới được xem báo cáo lợi nhuận."}), 403

    from_date = _parse_query_date(request.args.get("from_date"))
    to_date = _parse_query_date(request.args.get("to_date"))
    if from_date and to_date and from_date > to_date:
        return jsonify({"success": False, "message": "Từ ngày phải nhỏ hơn hoặc bằng Đến ngày."}), 400
    only_completed = (request.args.get("only_completed") or "").strip().lower() == "true"

    report = _compute_profit_report(
        from_date=from_date,
        to_date=to_date,
        only_completed=only_completed,
    )
    return jsonify({"success": True, **report})


@app.get("/api/reports/top-products")
@permission_required("view_reports")
def api_reports_top_products():
    """Top 5 sản phẩm áo dài bán chạy nhất (từ tất cả đơn không bị hủy)."""
    from_date = _parse_query_date(request.args.get("from_date"))
    to_date = _parse_query_date(request.args.get("to_date"))
    only_completed = (request.args.get("only_completed") or "").strip().lower() == "true"

    products = get_top_selling_products(
        limit=5,
        from_date=from_date,
        to_date=to_date,
        only_completed=only_completed,
    )
    return jsonify({"success": True, "data": products})


# =========================================================
# STOCK RECEIPTS (NHẬP HÀNG)
# =========================================================




# =========================================================
# STOCK LOGS (LỊCH SỬ BIẾN ĐỘNG KHO)
# =========================================================


# =========================================================
# ORDERS (QUẢN LÝ ĐƠN HÀNG)
# =========================================================

@app.get("/api/orders")
@login_required
def api_get_orders():
    from datetime import datetime, timedelta

    status = (request.args.get("status") or "").strip()
    q = (request.args.get("q") or request.args.get("keyword") or "").strip()
    khach_hang_id_raw = (request.args.get("khach_hang_id") or "").strip()
    channel = (request.args.get("channel") or "").strip()
    from_date = (request.args.get("from_date") or "").strip()
    to_date = (request.args.get("to_date") or "").strip()

    query = Order.query

    # Loc theo khach hang
    if khach_hang_id_raw:
        try:
            khach_hang_id = int(khach_hang_id_raw)
            if khach_hang_id <= 0:
                raise ValueError
        except ValueError:
            return jsonify({
                "success": False,
                "message": "Mã khách hàng không hợp lệ."
            }), 400

        query = query.filter(Order.khach_hang_id == khach_hang_id)

    # Loc theo trang thai don hang
    if status and status != "Tất cả":
        query = query.filter(Order.trang_thai == status)

    # Loc theo kenh ban
    if channel:
        query = query.filter(Order.kenh_ban == channel)

    # Loc theo ngay bat dau
    try:
        if from_date:
            start = datetime.strptime(from_date, "%Y-%m-%d")
            query = query.filter(Order.ngay_dat >= start)

        if to_date:
            end = datetime.strptime(to_date, "%Y-%m-%d") + timedelta(days=1)
            query = query.filter(Order.ngay_dat < end)
    except ValueError:
        return jsonify({
            "success": False,
            "message": "Ngày lọc không hợp lệ."
        }), 400

    # Tim kiem theo ma don, so dien thoai hoac ten khach hang
    if q:
        pattern = f"%{q}%"
        query = query.outerjoin(
            Customer,
            Order.khach_hang_id == Customer.id
        ).filter(
            or_(
                Order.ma_don_hang.ilike(pattern),
                Order.so_dien_thoai_nhan.ilike(pattern),
                Customer.ho_ten.ilike(pattern),
            )
        )

    rows = query.order_by(Order.id.desc()).all()

    # Dem so don dang cho xac nhan
    pending_count = Order.query.filter(
        Order.trang_thai == "Chờ xác nhận"
    ).count()

    return jsonify({
        "success": True,
        "orders": [o.to_dict() for o in rows],
        "pending_count": pending_count
    })


@app.get("/api/orders/<int:order_id>")
@login_required
def api_get_order_detail(order_id):
    order = db.session.get(Order, order_id)
    if not order:
        return jsonify({"success": False, "message": "Không tìm thấy đơn hàng."}), 404
    return jsonify({"success": True, "order": order.to_dict()})


@app.post("/api/orders")
@permission_required("manage_orders")
def api_create_order():
    data = json_body()
    ma_don_hang = (data.get("ma_don_hang") or "").strip().upper() or generate_code(
        "DH", Order, "ma_don_hang"
    )
    khach_hang_id = parse_int(data.get("khach_hang_id"))
    ten_khach_hang = (data.get("ten_khach_hang") or "").strip()
    dia_chi_giao = (data.get("dia_chi_giao") or "").strip()
    sdt_nhan = (data.get("so_dien_thoai_nhan") or "").strip()

    # Hỗ trợ cả mảng `items` lẫn dạng đơn lẻ `product_id` + `so_luong`
    raw_items = data.get("items")
    if not raw_items and data.get("product_id"):
        raw_items = [{"product_id": data.get("product_id"), "so_luong": data.get("so_luong", 1)}]

    if not raw_items or not sdt_nhan:
        return jsonify({"success": False, "message": "Vui lòng nhập đầy đủ thông tin đơn hàng."}), 400
    if khach_hang_id is None and not ten_khach_hang:
        return jsonify({"success": False, "message": "Vui lòng chọn hoặc nhập tên khách hàng."}), 400
    if not dia_chi_giao:
        dia_chi_giao = "Mua tại cửa hàng"
    if Order.query.filter_by(ma_don_hang=ma_don_hang).first():
        return jsonify({"success": False, "message": f"Mã đơn hàng '{ma_don_hang}' đã tồn tại."}), 409

    if khach_hang_id is not None:
        cust = db.session.get(Customer, khach_hang_id)
        if not cust:
            return jsonify({"success": False, "message": "Khách hàng không tồn tại."}), 404
    else:
        cust = Customer.query.filter_by(so_dien_thoai=sdt_nhan).first()
        if not cust:
            cust = Customer(
                ma_kh=generate_code("KH", Customer, "ma_kh"),
                ho_ten=ten_khach_hang,
                so_dien_thoai=sdt_nhan,
                dia_chi=dia_chi_giao,
            )
            db.session.add(cust)
            db.session.flush()

    giam_gia = parse_float(data.get("giam_gia"), 0.0)
    if giam_gia is None or giam_gia < 0:
        return jsonify({"success": False, "message": "Giảm giá không được âm."}), 400

    parsed_items = []
    seen_pids = set()
    tong_tien = 0.0
    for entry in raw_items:
        pid = parse_int(entry.get("product_id"))
        sl = parse_int(entry.get("so_luong"), 1)
        if pid is None or sl is None or sl <= 0:
            return jsonify({"success": False, "message": "Sản phẩm hoặc số lượng không hợp lệ."}), 400
        if pid in seen_pids:
            return jsonify({"success": False, "message": "Sản phẩm bị trùng trong đơn hàng."}), 400
        seen_pids.add(pid)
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
        # Lưu số lượng tồn trước khi bán
        ton_truoc = prod.so_luong_ton

        # Trừ số lượng sản phẩm trong kho
        prod.so_luong_ton -= sl

        # Ghi lịch sử biến động kho
        ghi_nhan_bien_dong_kho(
            prod=prod,
            loai_bien_dong="BAN_TAI_QUAY",
            so_luong_thay_doi=-sl,
            ton_truoc=ton_truoc,
            ma_tham_chieu=order.ma_don_hang,
            ghi_chu="Bán hàng trực tiếp tại quầy",
            user_id=current_user.id,
            kich_co=prod.kich_co
        )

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

    db.session.flush()
    sync_revenue_summaries(commit=False)
    db.session.commit()
    return jsonify({"success": True, "order": order.to_dict()}), 201

@app.put("/api/orders/<int:order_id>/status")
@permission_required("manage_orders")
def api_update_order_status(order_id):
    order = db.session.get(Order, order_id)

    if not order:
        return jsonify({
            "success": False,
            "message": "Không tìm thấy đơn hàng."
        }), 404

    new_status = (json_body().get("trang_thai") or "").strip()
    old_status = order.trang_thai

    if new_status not in ORDER_STATUSES:
        return jsonify({
            "success": False,
            "message": "Trạng thái không hợp lệ."
        }), 400

    if new_status == old_status:
        if old_status == "Đã hủy":
            return jsonify({
                "success": True,
                "message": "Đơn hàng đã được hủy trước đó.",
                "order": order.to_dict()
            }), 200

        return jsonify({
            "success": True,
            "order": order.to_dict(),
        })
    # Hủy đơn: hoàn tồn kho
    if old_status != "Đã hủy" and new_status == "Đã hủy":
        for item in order.items:
            if item.san_pham:
                prod = item.san_pham
                ton_truoc = prod.so_luong_ton
                prod.so_luong_ton += item.so_luong

                ghi_nhan_bien_dong_kho(
                    prod=prod,
                    loai_bien_dong="HUY_DON",
                    so_luong_thay_doi=item.so_luong,
                    ton_truoc=ton_truoc,
                    ma_tham_chieu=order.ma_don_hang,
                    ghi_chu="Hoàn tồn kho do đơn hàng bị hủy",
                    user_id=current_user.id,
                    kich_co=item.kich_co
                )

    # Khôi phục đơn từ Đã hủy: kiểm tra đủ tổng tồn kho theo từng sản phẩm rồi trừ lại
    elif old_status == "Đã hủy" and new_status != "Đã hủy":
        needed_by_product = {}
        for item in order.items:
            if not item.san_pham:
                return jsonify({
                    "success": False,
                    "message": f"Không đủ tồn kho để khôi phục '{item.ten_sp}'."
                }), 400
            needed_by_product[item.product_id] = needed_by_product.get(item.product_id, 0) + item.so_luong

        for pid, total_needed in needed_by_product.items():
            prod = db.session.get(AoDaiProduct, pid)
            if not prod or prod.so_luong_ton < total_needed:
                name = prod.ten_sp if prod else f"SP#{pid}"
                return jsonify({
                    "success": False,
                    "message": f"Không đủ tồn kho để khôi phục '{name}'."
                }), 400

        for item in order.items:
            prod = item.san_pham
            ton_truoc = prod.so_luong_ton
            prod.so_luong_ton -= item.so_luong

            ghi_nhan_bien_dong_kho(
                prod=prod,
                loai_bien_dong=(
                    "BAN_ONLINE"
                    if order.kenh_ban == "Online"
                    else "BAN_TAI_QUAY"
                ),
                so_luong_thay_doi=-item.so_luong,
                ton_truoc=ton_truoc,
                ma_tham_chieu=order.ma_don_hang,
                ghi_chu="Trừ lại tồn kho khi khôi phục đơn hàng",
                user_id=current_user.id,
                kich_co=item.kich_co
            )

    order.trang_thai = new_status
    db.session.flush()
    sync_revenue_summaries(commit=False)

    ghi_nhan_lich_su_don_hang(
        order=order,
        trang_thai_cu=old_status,
        trang_thai_moi=new_status,
        nguoi_thuc_hien=getattr(current_user, "full_name", None),
        ghi_chu="Cập nhật trạng thái đơn hàng"
    )

    db.session.commit()

    return jsonify({
        "success": True,
        "order": order.to_dict()
    })

# =========================================================
# CUSTOMERS (KHÁCH HÀNG)
# =========================================================

@app.get("/api/customers")
@permission_required("manage_customers")
def api_get_customers():
    q = (request.args.get("q") or "").strip()
    hang_khach_hang = (request.args.get("hang") or "").strip()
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
    customers = [c.to_dict() for c in rows]
    if hang_khach_hang in ("VIP", "Thường"):
        customers = [
            c for c in customers if c.get("hang_khach_hang") == hang_khach_hang
        ]
    return jsonify({"success": True, "customers": customers})


@app.post("/api/customers")
@permission_required("manage_customers")
def api_create_customer():
    data = json_body()
    ma_kh = (data.get("ma_kh") or "").strip().upper() or generate_code("KH", Customer, "ma_kh")
    ho_ten = (data.get("ho_ten") or "").strip()
    so_dien_thoai = (data.get("so_dien_thoai") or "").strip()
    email = (data.get("email") or "").strip()
    dia_chi = (data.get("dia_chi") or "").strip()

    if not ho_ten:
        return jsonify({"success": False, "message": "Họ tên khách hàng không được để trống."}), 400
    if len(ho_ten) > 120:
        return jsonify({"success": False, "message": "Họ tên không được vượt quá 120 ký tự."}), 400
    if len(so_dien_thoai) > 20:
        return jsonify({"success": False, "message": "Số điện thoại không được vượt quá 20 ký tự."}), 400
    if len(email) > 120:
        return jsonify({"success": False, "message": "Email không được vượt quá 120 ký tự."}), 400
    if len(dia_chi) > 255:
        return jsonify({"success": False, "message": "Địa chỉ không được vượt quá 255 ký tự."}), 400
    if Customer.query.filter_by(ma_kh=ma_kh).first():
        return jsonify({"success": False, "message": f"Mã khách hàng '{ma_kh}' đã tồn tại."}), 409
    if so_dien_thoai and Customer.query.filter_by(so_dien_thoai=so_dien_thoai).first():
        return jsonify({"success": False, "message": "Số điện thoại này đã được đăng ký."}), 409

    cust = Customer(
        ma_kh=ma_kh,
        ho_ten=ho_ten,
        so_dien_thoai=so_dien_thoai or None,
        email=email or None,
        dia_chi=dia_chi or None,
    )
    try:
        db.session.add(cust)
        db.session.commit()
        return jsonify({
            "success": True,
            "message": "Thêm khách hàng thành công.",
            "customer": cust.to_dict(),
        }), 201
    except IntegrityError:
        db.session.rollback()
        return jsonify({
            "success": False,
            "message": "Không thể thêm khách hàng do dữ liệu bị trùng.",
        }), 409
    except Exception:
        db.session.rollback()
        return jsonify({
            "success": False,
            "message": "Đã xảy ra lỗi khi thêm khách hàng.",
        }), 500


@app.put("/api/customers/<int:customer_id>")
@permission_required("manage_customers")
def api_update_customer(customer_id):
    khach_hang = db.session.get(Customer, customer_id)

    if khach_hang is None:
        return jsonify({
            "success": False,
            "message": "Không tìm thấy khách hàng cần cập nhật."
        }), 404

    data = json_body()

    ho_ten = (data.get("ho_ten") or "").strip()
    so_dien_thoai = (data.get("so_dien_thoai") or "").strip()
    email = (data.get("email") or "").strip()
    dia_chi = (data.get("dia_chi") or "").strip()

    if not ho_ten:
        return jsonify({
            "success": False,
            "message": "Họ tên khách hàng không được để trống."
        }), 400

    if len(ho_ten) > 120:
        return jsonify({
            "success": False,
            "message": "Họ tên không được vượt quá 120 ký tự."
        }), 400

    if len(so_dien_thoai) > 20:
        return jsonify({
            "success": False,
            "message": "Số điện thoại không được vượt quá 20 ký tự."
        }), 400

    if len(email) > 120:
        return jsonify({
            "success": False,
            "message": "Email không được vượt quá 120 ký tự."
        }), 400

    if len(dia_chi) > 255:
        return jsonify({
            "success": False,
            "message": "Địa chỉ không được vượt quá 255 ký tự."
        }), 400

    if so_dien_thoai:
        khach_hang_trung = Customer.query.filter(
            Customer.so_dien_thoai == so_dien_thoai,
            Customer.id != customer_id
        ).first()

        if khach_hang_trung:
            return jsonify({
                "success": False,
                "message": "Số điện thoại này đã được đăng ký bởi khách hàng khác."
            }), 409

    try:
        khach_hang.ho_ten = ho_ten
        khach_hang.so_dien_thoai = so_dien_thoai or None
        khach_hang.email = email or None
        khach_hang.dia_chi = dia_chi or None

        db.session.commit()

        return jsonify({
            "success": True,
            "message": "Cập nhật thông tin khách hàng thành công.",
            "customer": khach_hang.to_dict()
        }), 200

    except IntegrityError:
        db.session.rollback()

        return jsonify({
            "success": False,
            "message": "Không thể cập nhật khách hàng do dữ liệu bị trùng."
        }), 409

    except Exception:
        db.session.rollback()

        return jsonify({
            "success": False,
            "message": "Đã xảy ra lỗi khi cập nhật khách hàng."
        }), 500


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
    """Tự động bổ sung cột mới nếu bảng đã tồn tại từ bản trước (SQL Server / PostgreSQL / SQLite)."""
    try:
        inspector = inspect(db.engine)
        dialect = db.engine.dialect.name
        is_mssql = dialect == "mssql"
        is_pg = dialect == "postgresql"
        add_kw = "ADD" if is_mssql else "ADD COLUMN"
        dt_type = "TIMESTAMP" if is_pg else "DATETIME"
        bool_type = "BIT" if is_mssql else "BOOLEAN"
        bool_default = "0" if is_mssql else ("FALSE" if is_pg else "0")
        text_type = "NVARCHAR(MAX)" if is_mssql else "TEXT"

        if inspector.has_table("san_pham_ao_dai"):
            cols_info = {col["name"].lower(): col for col in inspector.get_columns("san_pham_ao_dai")}
            with db.engine.begin() as conn:
                if "image_url" not in cols_info:
                    conn.execute(text(f"ALTER TABLE san_pham_ao_dai {add_kw} image_url {text_type}"))
                elif is_pg:
                    # Nâng cấp từ VARCHAR(500) lên TEXT trên PostgreSQL để lưu được ảnh Data URL vĩnh viễn
                    col_type_str = str(cols_info["image_url"].get("type", "")).lower()
                    if "varchar" in col_type_str or "character varying" in col_type_str:
                        conn.execute(text("ALTER TABLE san_pham_ao_dai ALTER COLUMN image_url TYPE TEXT"))
                elif is_mssql:
                    col_type_str = str(cols_info["image_url"].get("type", "")).lower()
                    if "500" in col_type_str:
                        conn.execute(text("ALTER TABLE san_pham_ao_dai ALTER COLUMN image_url NVARCHAR(MAX) NULL"))
                if "gia_nhap" not in cols_info:
                    conn.execute(text(f"ALTER TABLE san_pham_ao_dai {add_kw} gia_nhap FLOAT NOT NULL DEFAULT 0"))
        if inspector.has_table("users"):
            user_cols = {col["name"].lower() for col in inspector.get_columns("users")}
            with db.engine.begin() as conn:
                if "last_login" not in user_cols:
                    conn.execute(text(f"ALTER TABLE users {add_kw} last_login {dt_type} NULL"))
        for order_tbl in ("app_don_hang", "don_hang"):
            if inspector.has_table(order_tbl):
                order_cols = {col["name"].lower() for col in inspector.get_columns(order_tbl)}
                with db.engine.begin() as conn:
                    if "phi_ship" not in order_cols:
                        conn.execute(text(f"ALTER TABLE {order_tbl} {add_kw} phi_ship FLOAT NOT NULL DEFAULT 0"))
                    if "vat_rate" not in order_cols:
                        conn.execute(text(f"ALTER TABLE {order_tbl} {add_kw} vat_rate FLOAT NOT NULL DEFAULT 0"))
                    if "thue_vat" not in order_cols:
                        conn.execute(text(f"ALTER TABLE {order_tbl} {add_kw} thue_vat FLOAT NOT NULL DEFAULT 0"))
                    if "goi_qua" not in order_cols:
                        conn.execute(text(f"ALTER TABLE {order_tbl} {add_kw} goi_qua {bool_type} NOT NULL DEFAULT {bool_default}"))
                    if "loi_chuc_thiep" not in order_cols:
                        conn.execute(text(f"ALTER TABLE {order_tbl} {add_kw} loi_chuc_thiep {text_type}"))
    except Exception as exc:
        print(f"[DB Migration] Bỏ qua kiểm tra cột: {exc}")


DEFAULT_PRODUCT_IMAGES = {
    "AD001": "https://i.pinimg.com/736x/0f/2f/04/0f2f04132f6e7a376fdb005601218780.jpg",
    "AD002": "https://i.pinimg.com/736x/10/59/3a/10593a733e269fb89205013f28683e8a.jpg",
    "AD003": "https://i.pinimg.com/736x/b4/ab/fe/b4abfe2e505ad53fa81fe48044822d6d.jpg",
    "AD004": "https://i.pinimg.com/736x/1f/1d/dd/1f1dddde0115cecb1750a8c61d9297da.jpg",
    "AD005": "https://i.pinimg.com/736x/15/1d/c5/151dc5fc839fe1f320e771bd26f3783e.jpg",
    "AD006": "https://i.pinimg.com/1200x/2c/c4/57/2cc4575a68a2aad6699f39ebd75bf94b.jpg",
}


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
                    image_url=DEFAULT_PRODUCT_IMAGES["AD001"],
                    gia_ban=1450000,
                    so_luong_ton=12,
                    nguong_toi_thieu=5,
                    mo_ta="Áo dài truyền thống mềm mại, tà rủ thướt tha, phù hợp dự lễ và chụp ảnh.",
                ),
                AoDaiProduct(
                    ma_sp="AD002",
                    ten_sp="Áo Dài Cách Tân Thêu Cành Mai Vàng",
                    loai_sp="Áo dài cách tân",
                    chat_lieu="Đũi tơ cao cấp",
                    kich_co="S",
                    mau_sac="Vàng nhạt",
                    mau_hex="#d4a03e",
                    image_url=DEFAULT_PRODUCT_IMAGES["AD002"],
                    gia_ban=1150000,
                    so_luong_ton=4,
                    nguong_toi_thieu=5,
                    mo_ta="Thiết kế tay lỡ trẻ trung, họa tiết cành mai thêu tay tinh xảo.",
                ),
                AoDaiProduct(
                    ma_sp="AD003",
                    ten_sp="Áo Dài Cưới Gấm Hoàng Gia Đỏ Son",
                    loai_sp="Áo dài cưới hỏi",
                    chat_lieu="Gấm Thượng Hải",
                    kich_co="L",
                    mau_sac="Đỏ son",
                    mau_hex="#9c1c22",
                    image_url=DEFAULT_PRODUCT_IMAGES["AD003"],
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
                    image_url=DEFAULT_PRODUCT_IMAGES["AD004"],
                    gia_ban=1350000,
                    so_luong_ton=15,
                    nguong_toi_thieu=5,
                    mo_ta="Phom 4 tà bay bổng, cổ tròn đính ngọc trai nhẹ nhàng, thanh lịch.",
                ),
                AoDaiProduct(
                    ma_sp="AD005",
                    ten_sp="Áo Dài Lụa Hoa Sen",
                    loai_sp="Áo dài dạ hội",
                    chat_lieu="Lụa tơ tằm cao cấp",
                    kich_co="L",
                    mau_sac="Xanh cổ vịt",
                    mau_hex="#145c63",
                    image_url=DEFAULT_PRODUCT_IMAGES["AD005"],
                    gia_ban=2350000,
                    so_luong_ton=2,
                    nguong_toi_thieu=4,
                    mo_ta="Chất lụa mịn sang trọng, họa tiết hoa sen tôn dáng cho sự kiện và lễ hội.",
                ),
                AoDaiProduct(
                    ma_sp="AD006",
                    ten_sp="Áo Dài Nữ Sinh Lụa Thái Tuấn",
                    loai_sp="Áo dài truyền thống",
                    chat_lieu="Lụa Thái Tuấn",
                    kich_co="S",
                    mau_sac="Trắng tinh khôi",
                    mau_hex="#e6dfd3",
                    image_url=DEFAULT_PRODUCT_IMAGES["AD006"],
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
    else:
        # Tự động bổ sung ảnh mặc định cho các sản phẩm đang trống image_url (đồng bộ giữa các máy)
        for ma_sp, img_url in DEFAULT_PRODUCT_IMAGES.items():
            prod = AoDaiProduct.query.filter_by(ma_sp=ma_sp).first()
            if prod and not prod.image_url:
                prod.image_url = img_url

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
    seed_default_banners()
    db.session.flush()

    if not Order.query.first():
        kh1 = Customer.query.filter_by(ma_kh="KH001").first()
        kh2 = Customer.query.filter_by(ma_kh="KH002").first()
        p_map = {p.ma_sp: p for p in AoDaiProduct.query.all()}
        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
        if kh1 and kh2 and all(k in p_map for k in ("AD001", "AD003", "AD007", "AD008", "AD009")):
            sample_specs = [
                {
                    "ma_don_hang": "DH260001",
                    "customer": kh1,
                    "kenh_ban": "Online",
                    "phuong_thuc_tt": "Chuyển khoản ngân hàng",
                    "trang_thai": "Hoàn thành",
                    "ma_giam_gia": "AODAI10",
                    "giam_gia": 295000.0,
                    "phi_ship": 0.0,
                    "ngay_dat": now_utc - timedelta(days=3),
                    "items": [(p_map["AD003"], 1)],
                },
                {
                    "ma_don_hang": "DH260002",
                    "customer": kh2,
                    "kenh_ban": "Tại quầy",
                    "phuong_thuc_tt": "Thanh toán tại cửa hàng",
                    "trang_thai": "Hoàn thành",
                    "ma_giam_gia": None,
                    "giam_gia": 0.0,
                    "phi_ship": 0.0,
                    "ngay_dat": now_utc - timedelta(days=2),
                    "items": [(p_map["AD001"], 1), (p_map["AD007"], 1)],
                },
                {
                    "ma_don_hang": "DH260003",
                    "customer": kh1,
                    "kenh_ban": "Online",
                    "phuong_thuc_tt": "Thanh toán khi nhận hàng (COD)",
                    "trang_thai": "Đang giao hàng",
                    "ma_giam_gia": "TET2026",
                    "giam_gia": 100000.0,
                    "phi_ship": 0.0,
                    "ngay_dat": now_utc - timedelta(days=1),
                    "items": [(p_map["AD008"], 1)],
                },
                {
                    "ma_don_hang": "DH260004",
                    "customer": kh2,
                    "kenh_ban": "Online",
                    "phuong_thuc_tt": "Chuyển khoản ngân hàng",
                    "trang_thai": "Chờ xác nhận",
                    "ma_giam_gia": "CHAOBAO",
                    "giam_gia": 50000.0,
                    "phi_ship": 30000.0,
                    "ngay_dat": now_utc,
                    "items": [(p_map["AD009"], 1)],
                },
            ]
            for spec in sample_specs:
                sub = sum(prod.gia_ban * qty for prod, qty in spec["items"])
                pay = max(0.0, sub - spec["giam_gia"]) + spec["phi_ship"]
                ord_obj = Order(
                    ma_don_hang=spec["ma_don_hang"],
                    khach_hang_id=spec["customer"].id,
                    tong_tien=sub,
                    giam_gia=spec["giam_gia"],
                    ma_giam_gia=spec["ma_giam_gia"],
                    phi_ship=spec["phi_ship"],
                    thanh_toan=pay,
                    phuong_thuc_tt=spec["phuong_thuc_tt"],
                    kenh_ban=spec["kenh_ban"],
                    dia_chi_giao=spec["customer"].dia_chi or "TP. Huế",
                    so_dien_thoai_nhan=spec["customer"].so_dien_thoai or "0912345678",
                    trang_thai=spec["trang_thai"],
                    ngay_dat=spec["ngay_dat"],
                )
                db.session.add(ord_obj)
                db.session.flush()
                for prod, qty in spec["items"]:
                    db.session.add(
                        OrderItem(
                            order_id=ord_obj.id,
                            product_id=prod.id,
                            ma_sp=prod.ma_sp,
                            ten_sp=prod.ten_sp,
                            kich_co=prod.kich_co,
                            mau_sac=prod.mau_sac,
                            so_luong=qty,
                            don_gia=prod.gia_ban,
                            thanh_tien=prod.gia_ban * qty,
                        )
                    )

    db.session.flush()
    _migrate_managed_disk_images_to_db(force=False)
    sync_revenue_summaries(commit=False)
    db.session.commit()


def _migrate_managed_disk_images_to_db(force: bool = False) -> int:
    """Chuyển ảnh đã upload cục bộ (/static/images/aodai/... & banner custom) sang Data URL lưu thẳng trong DB."""
    if not force:
        if app.config.get("TESTING"):
            return 0
        if os.environ.get("AODAI_DISK_IMAGES", "").strip().lower() in ("1", "true", "yes"):
            return 0

    import base64
    from pathlib import Path
    from models import HeroBanner
    from routes.inventory import IMAGE_MIME_MAP, MAX_CLOUD_INLINE_IMAGE_BYTES

    root = Path(app.root_path)
    migrated = 0

    for prod in AoDaiProduct.query.all():
        url = (prod.image_url or "").strip()
        if not url.startswith("/static/images/aodai/"):
            continue
        file_path = root / url.lstrip("/")
        if not file_path.is_file():
            continue
        try:
            raw = file_path.read_bytes()
        except OSError:
            continue
        if not raw or len(raw) > MAX_CLOUD_INLINE_IMAGE_BYTES:
            continue
        mime = IMAGE_MIME_MAP.get(file_path.suffix.lower(), "image/jpeg")
        prod.image_url = f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"
        migrated += 1

    for slide in HeroBanner.query.all():
        url = (slide.image_url or "").strip()
        if not url.startswith("/static/images/banners/custom_"):
            continue
        file_path = root / url.lstrip("/")
        if not file_path.is_file():
            continue
        try:
            raw = file_path.read_bytes()
        except OSError:
            continue
        if not raw or len(raw) > MAX_CLOUD_INLINE_IMAGE_BYTES:
            continue
        mime = IMAGE_MIME_MAP.get(file_path.suffix.lower(), "image/jpeg")
        slide.image_url = f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"
        migrated += 1

    return migrated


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
    ghi_chu_goc = lich_hen.ghi_chu or ""

    khung_gio = ""
    ma_sp = ""
    cac_dong_con_lai = []

    # Tach thong tin khung gio va ma san pham
    for dong in ghi_chu_goc.splitlines():
        if dong.startswith("[KHUNG_GIO]:"):
            khung_gio = dong.replace(
                "[KHUNG_GIO]:", "", 1
            ).strip()

        elif dong.startswith("[MA_SP]:"):
            ma_sp = dong.replace(
                "[MA_SP]:", "", 1
            ).strip()

        else:
            cac_dong_con_lai.append(dong)

    ghi_chu_khach = "\n".join(cac_dong_con_lai).strip()

    # Lay thong tin khach hang
    khach_hang = Customer.query.filter_by(
        ma_kh=lich_hen.ma_kh
    ).first()

    # Lay thong tin mau ao dai
    san_pham = None

    if ma_sp:
        san_pham = AoDaiProduct.query.filter_by(
            ma_sp=ma_sp
        ).first()

    return {
        "ma_lich_hen": lich_hen.ma_lich_hen,
        "ma_kh": lich_hen.ma_kh,

        "ho_ten": (
            khach_hang.ho_ten if khach_hang else ""
        ),

        "so_dien_thoai": (
            khach_hang.so_dien_thoai if khach_hang else ""
        ),

        "ngay_thu_do": lich_hen.ngay_thu_do.isoformat(),

        "khung_gio": khung_gio,
        "ma_sp": ma_sp,

        "ten_sp": (
            san_pham.ten_sp if san_pham else ""
        ),

        "ngay_hen_giao_ao": (
            lich_hen.ngay_hen_giao_ao.isoformat()
            if lich_hen.ngay_hen_giao_ao else None
        ),

        "trang_thai": lich_hen.trang_thai,
        "ghi_chu": ghi_chu_khach
    }


# Lay danh sach hoac loc lich hen theo ngay
@app.get("/api/appointments")
@permission_required("manage_customers")
def api_get_appointments():
    ngay_loc = request.args.get("date")
    ma_kh = (request.args.get("ma_kh") or "").strip()
    try:
        if ma_kh:
            ket_qua, danh_sach = (
                dich_vu_lich_hen.lay_lich_hen_theo_ma_kh(ma_kh)
            )

            if not ket_qua:
                return jsonify({
                    "success": False,
                    "message": danh_sach
                }), 400

            if ngay_loc:
                ngay_thu_do = date.fromisoformat(ngay_loc)
                danh_sach = [
                    lich_hen for lich_hen in danh_sach
                    if lich_hen.ngay_thu_do == ngay_thu_do
                ]

        elif ngay_loc:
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

    except RuntimeError:
        return jsonify({
            "success": True,
            "appointments": []
        }), 200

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

    except RuntimeError:
        return jsonify({
            "success": True,
            "appointments": []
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
        so_dien_thoai = str(data.get("so_dien_thoai") or "").strip()
        email = str(data.get("email") or "").strip()
        ngay_thu_do_text = str(data.get("ngay_thu_do") or "").strip()
        khung_gio = str(data.get("khung_gio") or "").strip()
        ma_sp = str(data.get("ma_sp") or "").strip()
        ghi_chu = str(data.get("ghi_chu") or "").strip()

        # 1. Kiem tra thong tin bat buoc
        if not ho_ten or not so_dien_thoai or not ngay_thu_do_text or not khung_gio:
            return jsonify({
                "success": False,
                "message": "Vui lòng nhập họ tên, số điện thoại, ngày và khung giờ thử đồ."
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
            if (
                len(email) > 120
                or "@" not in email
                or "." not in email.split("@")[-1]
            ):
                return jsonify({
                    "success": False,
                    "message": "Email không hợp lệ."
                }), 400

        # 4. Kiem tra khung gio
        khung_gio_hop_le = {
            "08:00 - 10:00",
            "10:00 - 12:00",
            "14:00 - 16:00",
            "16:00 - 18:00"
        }

        if khung_gio not in khung_gio_hop_le:
            return jsonify({
                "success": False,
                "message": "Khung giờ thử đồ không hợp lệ."
            }), 400

        # 5. Kiem tra ngay thu do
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

        # 6. Kiem tra mau ao dai neu khach hang da chon
        san_pham = None

        if ma_sp:
            if len(ma_sp) > 50:
                return jsonify({
                    "success": False,
                    "message": "Mã mẫu áo dài không hợp lệ."
                }), 400

            san_pham = AoDaiProduct.query.filter_by(
                ma_sp=ma_sp
            ).first()

            if san_pham is None:
                return jsonify({
                    "success": False,
                    "message": "Mẫu áo dài đã chọn không tồn tại."
                }), 400

        # 7. Tim khach hang theo so dien thoai
        khach_hang = Customer.query.filter_by(
            so_dien_thoai=so_dien_thoai
        ).first()

        khach_hang_moi = False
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

        # 7.1 Dong bo khach hang sang dbo.khach_hang (chi khi dung SQL Server legacy)
        if not dich_vu_lich_hen.kho_lich_hen._use_sqlalchemy():
            dich_vu_khach_hang = DichVuKhachHang()

            khach_hang_legacy = (
                dich_vu_khach_hang.kho_khach_hang.tim_khach_hang_theo_ma(
                    khach_hang.ma_kh
                )
            )

            if khach_hang_legacy is None:
                khach_hang_dong_bo = KhachHang(
                    ma_kh=khach_hang.ma_kh,
                    ho_ten=khach_hang.ho_ten,
                    so_dien_thoai=khach_hang.so_dien_thoai,
                    email=khach_hang.email,
                    dia_chi=khach_hang.dia_chi
                )

                dong_bo_thanh_cong, thong_bao_dong_bo = (
                    dich_vu_khach_hang.them_khach_hang(
                        khach_hang_dong_bo
                    )
                )

                if not dong_bo_thanh_cong:
                    return jsonify({
                        "success": False,
                        "message": (
                            "Không thể đồng bộ thông tin khách hàng: "
                            + thong_bao_dong_bo
                        )
                    }), 500
        # 8. Luu thong tin khung gio va mau ao dai trong GhiChu
        cac_dong_ghi_chu = [
            f"[KHUNG_GIO]:{khung_gio}"
        ]

        if ma_sp:
            cac_dong_ghi_chu.append(f"[MA_SP]:{ma_sp}")

        if ghi_chu:
            cac_dong_ghi_chu.append(ghi_chu)

        ghi_chu_luu = "\n".join(cac_dong_ghi_chu)

        if len(ghi_chu_luu) > 1000:
            return jsonify({
                "success": False,
                "message": "Thông tin đặt lịch vượt quá giới hạn lưu trữ."
            }), 400

        # 9. Tao lich hen
        ma_lich_hen = datetime.now(timezone.utc).strftime(
            "LH%y%m%d%H%M%S%f"
        )


        lich_hen = LichHen(
            ma_lich_hen=ma_lich_hen,
            ma_kh=khach_hang.ma_kh,
            ngay_thu_do=ngay_thu_do,
            ngay_hen_giao_ao=None,
            trang_thai="Đã đặt",
            ghi_chu=ghi_chu_luu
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
            "appointment": lich_hen_to_dict(lich_hen),
            "product": (
                {
                    "ma_sp": san_pham.ma_sp,
                    "ten_sp": san_pham.ten_sp
                }
                if san_pham else None
            )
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

    except RuntimeError:
        return jsonify({
            "success": True,
            "appointments": []
        }), 200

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

    except RuntimeError:
        return jsonify({
            "success": True,
            "appointments": []
        }), 200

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

    except RuntimeError:
        return jsonify({
            "success": True,
            "appointments": []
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

    except RuntimeError:
        return jsonify({
            "success": True,
            "appointments": []
        }), 200

    except Exception as e:

        return jsonify({
            "success": False,
            "message": str(e)
        }), 500

def _is_safe_backup_image_url(url: str) -> bool:
    clean = (url or "").strip()
    if not clean:
        return True
    if clean.startswith(("https://", "http://", "/static/")):
        return len(clean) <= 1000
    if clean.startswith("data:image/"):
        return len(clean) <= 4 * 1024 * 1024
    return False


@app.get("/api/admin/backup/catalog")
@permission_required("manage_products")
def api_export_catalog_backup():
    """Xuất toàn bộ danh sách sản phẩm (kèm ảnh), banner và voucher thành JSON để lưu dự phòng."""
    products = [
        p.to_dict() for p in AoDaiProduct.query.order_by(AoDaiProduct.id.asc()).all()
    ]
    banners = [
        b.to_dict()
        for b in HeroBanner.query.order_by(
            HeroBanner.sort_order.asc(), HeroBanner.id.asc()
        ).all()
    ]
    vouchers = [
        v.to_dict() for v in Voucher.query.order_by(Voucher.id.asc()).all()
    ]
    return jsonify(
        {
            "success": True,
            "version": 1,
            "exported_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "summary": {
                "products": len(products),
                "banners": len(banners),
                "vouchers": len(vouchers),
            },
            "products": products,
            "banners": banners,
            "vouchers": vouchers,
        }
    )


@app.post("/api/admin/restore/catalog")
@permission_required("manage_products")
def api_restore_catalog_backup():
    """Khôi phục danh sách áo dài (kèm ảnh), banner và voucher từ file JSON sao lưu."""
    import json as _json

    payload = None
    uploaded = request.files.get("file")
    if uploaded and uploaded.filename:
        try:
            payload = _json.loads(uploaded.read().decode("utf-8"))
        except Exception:
            return jsonify(
                {"success": False, "message": "File backup JSON không hợp lệ."}
            ), 400
    else:
        payload = request.get_json(silent=True)

    if not isinstance(payload, dict):
        return jsonify(
            {"success": False, "message": "Dữ liệu khôi phục phải là JSON object hợp lệ."}
        ), 400

    products_raw = payload.get("products") or []
    banners_raw = payload.get("banners") or []
    vouchers_raw = payload.get("vouchers") or []

    if not isinstance(products_raw, list) or not isinstance(banners_raw, list) or not isinstance(vouchers_raw, list):
        return jsonify(
            {"success": False, "message": "Cấu trúc danh sách backup không hợp lệ."}
        ), 400

    if not products_raw and not banners_raw and not vouchers_raw:
        return jsonify(
            {"success": False, "message": "File sao lưu không có sản phẩm, banner hoặc voucher nào."}
        ), 400

    if len(products_raw) > 2000 or len(banners_raw) > 200 or len(vouchers_raw) > 500:
        return jsonify(
            {"success": False, "message": "Số lượng bản ghi vượt quá giới hạn khôi phục."}
        ), 400

    created_products = 0
    updated_products = 0
    restored_banners = 0
    restored_vouchers = 0

    for item in products_raw:
        if not isinstance(item, dict):
            continue
        ma_sp = str(item.get("ma_sp") or "").strip().upper()[:30]
        ten_sp = str(item.get("ten_sp") or "").strip()[:150]
        if not ma_sp or not ten_sp:
            continue

        raw_img = str(item.get("image_url") or "").strip()
        if not _is_safe_backup_image_url(raw_img):
            raw_img = ""

        gia_ban = max(0.0, float(parse_float(item.get("gia_ban"), 0.0) or 0.0))
        gia_nhap = max(0.0, float(parse_float(item.get("gia_nhap"), 0.0) or 0.0))
        so_luong_ton = max(0, int(parse_int(item.get("so_luong_ton"), 0) or 0))
        nguong_toi_thieu = max(0, int(parse_int(item.get("nguong_toi_thieu"), 5) or 0))

        existing = AoDaiProduct.query.filter_by(ma_sp=ma_sp).first()
        if existing:
            existing.ten_sp = ten_sp
            existing.loai_sp = str(item.get("loai_sp") or existing.loai_sp or "Áo dài truyền thống").strip()[:80]
            existing.chat_lieu = str(item.get("chat_lieu") or existing.chat_lieu or "Lụa tơ tằm").strip()[:80]
            existing.kich_co = str(item.get("kich_co") or existing.kich_co or "M").strip()[:20]
            existing.mau_sac = str(item.get("mau_sac") or existing.mau_sac or "Đỏ đô").strip()[:50]
            existing.mau_hex = str(item.get("mau_hex") or existing.mau_hex or "#8b1e24").strip()[:20]
            if raw_img:
                existing.image_url = raw_img
            existing.gia_ban = gia_ban
            existing.gia_nhap = gia_nhap
            existing.so_luong_ton = so_luong_ton
            existing.nguong_toi_thieu = nguong_toi_thieu
            existing.trang_thai = str(item.get("trang_thai") or existing.trang_thai or "Đang kinh doanh").strip()[:30]
            if item.get("mo_ta") is not None:
                existing.mo_ta = str(item.get("mo_ta") or "")
            updated_products += 1
        else:
            db.session.add(
                AoDaiProduct(
                    ma_sp=ma_sp,
                    ten_sp=ten_sp,
                    loai_sp=str(item.get("loai_sp") or "Áo dài truyền thống").strip()[:80],
                    chat_lieu=str(item.get("chat_lieu") or "Lụa tơ tằm").strip()[:80],
                    kich_co=str(item.get("kich_co") or "M").strip()[:20],
                    mau_sac=str(item.get("mau_sac") or "Đỏ đô").strip()[:50],
                    mau_hex=str(item.get("mau_hex") or "#8b1e24").strip()[:20],
                    image_url=raw_img or None,
                    gia_ban=gia_ban,
                    gia_nhap=gia_nhap,
                    so_luong_ton=so_luong_ton,
                    nguong_toi_thieu=nguong_toi_thieu,
                    trang_thai=str(item.get("trang_thai") or "Đang kinh doanh").strip()[:30],
                    mo_ta=str(item.get("mo_ta") or ""),
                )
            )
            created_products += 1

    existing_banners = {
        (b.title or "").strip().lower(): b for b in HeroBanner.query.all()
    }
    for b_item in banners_raw:
        if not isinstance(b_item, dict):
            continue
        title = str(b_item.get("title") or "").strip()[:180]
        if not title:
            continue
        b_img = str(b_item.get("image_url") or "").strip()
        if not _is_safe_backup_image_url(b_img):
            b_img = ""
        theme = str(b_item.get("theme") or "theme-tet").strip()
        if theme not in ("theme-tet", "theme-wedding", "theme-heritage"):
            theme = "theme-tet"
        existing_b = existing_banners.get(title.lower())
        if existing_b:
            existing_b.badge = str(b_item.get("badge") or existing_b.badge)[:100]
            existing_b.description = str(b_item.get("description") or "")[:500]
            existing_b.cta_label = str(b_item.get("cta_label") or existing_b.cta_label)[:80]
            existing_b.cta_category = str(b_item.get("cta_category") or "")[:80]
            existing_b.theme = theme
            if b_img:
                existing_b.image_url = b_img
            existing_b.sort_order = int(parse_int(b_item.get("sort_order"), existing_b.sort_order) or 1)
            existing_b.is_active = bool(b_item.get("is_active", True))
        else:
            new_b = HeroBanner(
                badge=str(b_item.get("badge") or "🌸 Bộ Sưu Tập Mới")[:100],
                title=title,
                description=str(b_item.get("description") or "")[:500],
                cta_label=str(b_item.get("cta_label") or "Khám phá ngay →")[:80],
                cta_category=str(b_item.get("cta_category") or "")[:80],
                theme=theme,
                image_url=b_img or None,
                sort_order=int(parse_int(b_item.get("sort_order"), 1) or 1),
                is_active=bool(b_item.get("is_active", True)),
            )
            db.session.add(new_b)
            existing_banners[title.lower()] = new_b
        restored_banners += 1

    for v_item in vouchers_raw:
        if not isinstance(v_item, dict):
            continue
        code = str(v_item.get("code") or "").strip().upper()[:30]
        if not code:
            continue
        existing_v = Voucher.query.filter_by(code=code).first()
        discount_type = str(v_item.get("discount_type") or "fixed").strip().lower()
        if discount_type not in ("percent", "fixed"):
            discount_type = "fixed"
        val = max(0.0, float(parse_float(v_item.get("value"), 0.0) or 0.0))
        min_order = max(0.0, float(parse_float(v_item.get("min_order"), 0.0) or 0.0))
        max_disc = parse_float(v_item.get("max_discount"), None)
        usage_limit = parse_int(v_item.get("usage_limit"), None)
        if existing_v:
            existing_v.discount_type = discount_type
            existing_v.value = val
            existing_v.max_discount = max_disc
            existing_v.min_order = min_order
            existing_v.label = str(v_item.get("label") or existing_v.label or "")[:200]
            existing_v.usage_limit = usage_limit
            existing_v.is_active = bool(v_item.get("is_active", True))
        else:
            db.session.add(
                Voucher(
                    code=code,
                    discount_type=discount_type,
                    value=val,
                    max_discount=max_disc,
                    min_order=min_order,
                    label=str(v_item.get("label") or "")[:200],
                    usage_limit=usage_limit,
                    used_count=max(0, int(parse_int(v_item.get("used_count"), 0) or 0)),
                    is_active=bool(v_item.get("is_active", True)),
                )
            )
        restored_vouchers += 1

    db.session.commit()
    return jsonify(
        {
            "success": True,
            "created_products": created_products,
            "updated_products": updated_products,
            "restored_banners": restored_banners,
            "restored_vouchers": restored_vouchers,
            "message": (
                f"Đã khôi phục {created_products + updated_products} sản phẩm "
                f"(+{created_products} mới, {updated_products} cập nhật), "
                f"{restored_banners} banner và {restored_vouchers} voucher."
            ),
        }
    )


if __name__ == "__main__":
    print(f"[Database] Đang kết nối tới: {_describe_database_target(app.config.get('SQLALCHEMY_DATABASE_URI', ''))}")
    init_database()
    port = int(os.environ.get("PORT", 5000))
    app.run(
        host="0.0.0.0",
        port=port,
        debug=os.environ.get("FLASK_DEBUG", "false").lower() == "true",
    )

