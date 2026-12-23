import base64
import importlib.util
import os
import uuid
from datetime import date, datetime, timedelta, timezone
from functools import wraps
from urllib.parse import parse_qsl, quote_plus, urlencode, urlsplit, urlunsplit
from werkzeug.utils import secure_filename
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

        # Tự động chọn driver PostgreSQL khả dụng trong môi trường hiện tại
        has_psycopg2 = importlib.util.find_spec("psycopg2") is not None
        has_psycopg = importlib.util.find_spec("psycopg") is not None
        if url.startswith("postgresql://") and not has_psycopg2 and has_psycopg:
            url = "postgresql+psycopg://" + url[len("postgresql://"):]
        elif url.startswith("postgresql+psycopg://") and not has_psycopg and has_psycopg2:
            url = "postgresql://" + url[len("postgresql+psycopg://"):]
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

db.init_app(app)
def _get_security_db_conn():
    return db.engine.raw_connection()


app.register_blueprint(create_account_security_blueprint(_get_security_db_conn))
login_manager = LoginManager()
login_manager.init_app(app)

app.register_blueprint(store_bp)
app.register_blueprint(inventory_bp)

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
    stamp = datetime.utcnow().strftime("%y%m%d")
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


ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "gif"}
IMAGE_MIME_MAP = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
    "gif": "image/gif",
}
MAX_IMAGE_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_CLOUD_INLINE_IMAGE_BYTES = 2 * 1024 * 1024  # 2 MB cho lưu vĩnh viễn trong DB


@app.post("/api/products/upload-image")
@permission_required("manage_products")
def api_upload_product_image():
    if "image" not in request.files:
        return jsonify({"success": False, "message": "Vui lòng chọn một file ảnh."}), 400

    file = request.files["image"]
    if not file or not file.filename:
        return jsonify({"success": False, "message": "Chưa có file ảnh nào được chọn."}), 400

    original_name = secure_filename(file.filename)
    ext = original_name.rsplit(".", 1)[-1].lower() if "." in original_name else ""
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        return jsonify(
            {
                "success": False,
                "message": "Định dạng ảnh không hợp lệ (chỉ hỗ trợ PNG, JPG, JPEG, WEBP, GIF).",
            }
        ), 400

    file_bytes = file.read()
    if not file_bytes:
        return jsonify({"success": False, "message": "File ảnh bị trống."}), 400
    if len(file_bytes) > MAX_IMAGE_SIZE_BYTES:
        return jsonify(
            {"success": False, "message": "Kích thước ảnh vượt quá giới hạn 5 MB."}
        ), 400

    unique_name = f"aodai_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}.{ext}"

    # Trên Cloud/Render (Linux hoặc có DATABASE_URL Postgres), lưu dạng Data URL vào DB
    # để ảnh không bao giờ bị mất khi Render khởi động lại ổ đĩa tạm!
    use_inline_db = (os.name != "nt" or os.environ.get("DATABASE_URL", "").startswith(("postgres://", "postgresql://"))) and not app.config.get("TESTING")
    if use_inline_db:
        if len(file_bytes) > MAX_CLOUD_INLINE_IMAGE_BYTES:
            return jsonify(
                {
                    "success": False,
                    "message": "Ảnh tải lên web online cần dưới 2 MB để lưu vĩnh viễn trong cơ sở dữ liệu.",
                }
            ), 400
        mime = IMAGE_MIME_MAP.get(ext, "image/jpeg")
        b64 = base64.b64encode(file_bytes).decode("ascii")
        image_url = f"data:{mime};base64,{b64}"
        return jsonify(
            {
                "success": True,
                "message": "Tải ảnh áo dài thành công (sẽ lưu vĩnh viễn cùng sản phẩm)!",
                "image_url": image_url,
                "filename": unique_name,
            }
        ), 201

    upload_dir = os.path.join(app.root_path, "static", "uploads", "products")
    os.makedirs(upload_dir, exist_ok=True)
    save_path = os.path.join(upload_dir, unique_name)
    with open(save_path, "wb") as f:
        f.write(file_bytes)

    image_url = f"/static/uploads/products/{unique_name}"
    return jsonify(
        {
            "success": True,
            "message": "Tải ảnh áo dài lên thành công!",
            "image_url": image_url,
            "filename": unique_name,
        }
    ), 201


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
    try:
        LastLoginTracker(_get_security_db_conn).record_login(user.id)
    except Exception:
        pass
    return jsonify({"success": True, "message": "Đăng nhập thành công!", "user": user.to_dict()})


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

    return jsonify(
        {
            "success": True,
            "role": current_user.role,
            "can_view_reports": can_view_reports,
            "kpi": kpi,
            "revenue_by_day": revenue_by_day,
            "daily_history": daily_history,
            "revenue_by_month": revenue_by_month,
            "top_products": top_products,
            "alerts": alerts,
        }
    )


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
            "success": False,
            "message": "Đơn hàng đang ở trạng thái này."
        }), 400
    allowed_transitions = {
        "Chờ xác nhận": ["Đã xác nhận", "Đã hủy"],
        "Đã xác nhận": ["Đang chuẩn bị hàng", "Đã hủy"],
        "Đang chuẩn bị hàng": ["Đang giao hàng", "Đã hủy"],
        "Đang giao hàng": ["Hoàn thành"],
        "Hoàn thành": [],
        "Đã hủy": ["Đã xác nhận", "Đang chuẩn bị hàng"],
    }

    if new_status not in allowed_transitions.get(old_status, []):
        return jsonify({
            "success": False,
            "message": (
                f"Không thể chuyển đơn từ '{old_status}' "
                f"sang '{new_status}'."
            )
        }), 400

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
    sync_revenue_summaries(commit=False)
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


# ==================== CUSTOMERS API ====================

# Lay danh sach khach hang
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

    customers = query.order_by(Customer.id.asc()).all()

    danh_sach_khach_hang = [
        customer.to_dict() for customer in customers
    ]

    if hang_khach_hang in ("VIP", "Thường"):
        danh_sach_khach_hang = [
            customer for customer in danh_sach_khach_hang
            if customer["hang_khach_hang"] == hang_khach_hang
        ]

    return jsonify({
        "success": True,
        "customers": danh_sach_khach_hang
    }), 200


# Them khach hang moi
@app.post("/api/customers")
@permission_required("manage_customers")
def api_create_customer():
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
        khach_hang_trung = Customer.query.filter_by(
            so_dien_thoai=so_dien_thoai
        ).first()

        if khach_hang_trung:
            return jsonify({
                "success": False,
                "message": "Số điện thoại này đã được đăng ký."
            }), 409

    khach_hang = Customer(
        ma_kh=generate_code("KH", Customer, "ma_kh"),
        ho_ten=ho_ten,
        so_dien_thoai=so_dien_thoai or None,
        email=email or None,
        dia_chi=dia_chi or None,
    )

    try:
        db.session.add(khach_hang)
        db.session.commit()

        return jsonify({
            "success": True,
            "message": "Thêm khách hàng thành công.",
            "customer": khach_hang.to_dict()
        }), 201

    except IntegrityError:
        db.session.rollback()

        return jsonify({
            "success": False,
            "message": "Không thể thêm khách hàng do dữ liệu bị trùng."
        }), 409

    except Exception:
        db.session.rollback()

        return jsonify({
            "success": False,
            "message": "Đã xảy ra lỗi khi thêm khách hàng."
        }), 500
# Cap nhat thong tin khach hang
@app.put("/api/customers/<int:customer_id>")
@permission_required("manage_customers")
def api_update_customer(customer_id):
    khach_hang = Customer.query.get(customer_id)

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

        # 7.1 Dong bo khach hang sang dbo.khach_hang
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
        ma_lich_hen = datetime.utcnow().strftime(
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

if __name__ == "__main__":
    print(f"[Database] Đang kết nối tới: {_describe_database_target(app.config.get('SQLALCHEMY_DATABASE_URI', ''))}")
    init_database()
    port = int(os.environ.get("PORT", 5000))
    app.run(
        host="0.0.0.0",
        port=port,
        debug=os.environ.get("FLASK_DEBUG", "false").lower() == "true",
    )
