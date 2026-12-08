import os
from datetime import datetime
from functools import wraps

from flask import Flask, jsonify, render_template_string, request
from flask_login import (
    LoginManager,
    UserMixin,
    current_user,
    login_required,
    login_user,
    logout_user,
)
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "aodai-secret-key-2026")
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get(
    "DATABASE_URL", "sqlite:///quan_ly_cua_hang_ao_dai.db"
)
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

db = SQLAlchemy(app)
login_manager = LoginManager()
login_manager.init_app(app)

ROLES = ["admin", "manager", "employee"]
ROLE_NAMES = {
    "admin": "Quản trị viên",
    "manager": "Quản lý",
    "employee": "Nhân viên",
}
ROLE_PERMISSIONS = {
    "admin": {
        "manage_accounts",
        "manage_products",
        "manage_inventory",
        "manage_customers",
        "manage_orders",
        "view_reports",
    },
    "manager": {
        "manage_products",
        "manage_inventory",
        "manage_customers",
        "manage_orders",
        "view_reports",
    },
    "employee": {
        "manage_customers",
        "manage_orders",
    },
}

ORDER_STATUSES = [
    "Chờ xác nhận",
    "Đã xác nhận",
    "Đang chuẩn bị hàng",
    "Đang giao hàng",
    "Hoàn thành",
    "Đã hủy",
]


# =========================================================
# MODELS (Ánh xạ các bảng cốt lõi của cửa hàng áo dài)
# =========================================================

class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    full_name = db.Column(db.String(100), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="employee")
    is_active_account = db.Column(db.Boolean, nullable=False, default=True)

    @property
    def is_active(self):
        return self.is_active_account

    def set_password(self, raw_password: str):
        self.password_hash = generate_password_hash(raw_password)

    def check_password(self, raw_password: str) -> bool:
        return check_password_hash(self.password_hash, raw_password)

    def has_permission(self, perm: str) -> bool:
        return perm in ROLE_PERMISSIONS.get(self.role, set())

    def to_dict(self):
        return {
            "id": self.id,
            "username": self.username,
            "full_name": self.full_name,
            "role": self.role,
            "role_name": ROLE_NAMES.get(self.role, self.role),
            "is_active": self.is_active_account,
        }


class AoDaiProduct(db.Model):
    __tablename__ = "san_pham_ao_dai"

    id = db.Column(db.Integer, primary_key=True)
    ma_sp = db.Column(db.String(30), unique=True, nullable=False)
    ten_sp = db.Column(db.String(150), nullable=False)
    loai_sp = db.Column(db.String(80), nullable=False, default="Áo dài truyền thống")
    chat_lieu = db.Column(db.String(80), nullable=False, default="Lụa tơ tằm")
    kich_co = db.Column(db.String(20), nullable=False, default="M")
    mau_sac = db.Column(db.String(50), nullable=False, default="Đỏ đô")
    gia_ban = db.Column(db.Float, nullable=False)
    so_luong_ton = db.Column(db.Integer, nullable=False, default=0)
    nguong_toi_thieu = db.Column(db.Integer, nullable=False, default=5)
    trang_thai = db.Column(db.String(30), nullable=False, default="Đang kinh doanh")
    mo_ta = db.Column(db.Text, nullable=True)

    @property
    def can_canh_bao(self) -> bool:
        return self.trang_thai == "Đang kinh doanh" and self.so_luong_ton <= self.nguong_toi_thieu

    @property
    def trang_thai_ton(self) -> str:
        if self.so_luong_ton <= 0:
            return "Hết hàng"
        if self.so_luong_ton <= self.nguong_toi_thieu:
            return "Sắp hết hàng"
        return "Còn hàng"

    def to_dict(self):
        thieu_hut = max(0, self.nguong_toi_thieu - self.so_luong_ton)
        goi_y_nhap = (self.nguong_toi_thieu * 2 - self.so_luong_ton) if self.can_canh_bao else 0
        return {
            "id": self.id,
            "ma_sp": self.ma_sp,
            "ten_sp": self.ten_sp,
            "loai_sp": self.loai_sp,
            "chat_lieu": self.chat_lieu,
            "kich_co": self.kich_co,
            "mau_sac": self.mau_sac,
            "gia_ban": self.gia_ban,
            "so_luong_ton": self.so_luong_ton,
            "nguong_toi_thieu": self.nguong_toi_thieu,
            "thieu_hut": thieu_hut,
            "goi_y_nhap": max(0, goi_y_nhap),
            "trang_thai": self.trang_thai,
            "trang_thai_ton": self.trang_thai_ton,
            "can_canh_bao": self.can_canh_bao,
            "mo_ta": self.mo_ta or "",
        }


class Customer(db.Model):
    __tablename__ = "khach_hang"

    id = db.Column(db.Integer, primary_key=True)
    ma_kh = db.Column(db.String(30), unique=True, nullable=False)
    ho_ten = db.Column(db.String(120), nullable=False)
    so_dien_thoai = db.Column(db.String(20), nullable=True)
    email = db.Column(db.String(120), nullable=True)
    dia_chi = db.Column(db.String(255), nullable=True)

    def to_dict(self):
        return {
            "id": self.id,
            "ma_kh": self.ma_kh,
            "ho_ten": self.ho_ten,
            "so_dien_thoai": self.so_dien_thoai or "",
            "email": self.email or "",
            "dia_chi": self.dia_chi or "",
        }


class Order(db.Model):
    __tablename__ = "don_hang"

    id = db.Column(db.Integer, primary_key=True)
    ma_don_hang = db.Column(db.String(30), unique=True, nullable=False)
    khach_hang_id = db.Column(db.Integer, db.ForeignKey("khach_hang.id"), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey("san_pham_ao_dai.id"), nullable=False)
    so_luong = db.Column(db.Integer, nullable=False, default=1)
    tong_tien = db.Column(db.Float, nullable=False)
    giam_gia = db.Column(db.Float, nullable=False, default=0.0)
    thanh_toan = db.Column(db.Float, nullable=False)
    dia_chi_giao = db.Column(db.String(255), nullable=False)
    so_dien_thoai_nhan = db.Column(db.String(20), nullable=False)
    trang_thai = db.Column(db.String(40), nullable=False, default="Chờ xác nhận")
    ghi_chu = db.Column(db.Text, nullable=True)
    ngay_dat = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    khach_hang = db.relationship("Customer", backref="don_hangs")
    san_pham = db.relationship("AoDaiProduct", backref="don_hangs")

    def to_dict(self):
        return {
            "id": self.id,
            "ma_don_hang": self.ma_don_hang,
            "khach_hang_id": self.khach_hang_id,
            "ten_khach_hang": self.khach_hang.ho_ten if self.khach_hang else "",
            "product_id": self.product_id,
            "ma_sp": self.san_pham.ma_sp if self.san_pham else "",
            "ten_sp": self.san_pham.ten_sp if self.san_pham else "",
            "so_luong": self.so_luong,
            "tong_tien": self.tong_tien,
            "giam_gia": self.giam_gia,
            "thanh_toan": self.thanh_toan,
            "dia_chi_giao": self.dia_chi_giao,
            "so_dien_thoai_nhan": self.so_dien_thoai_nhan,
            "trang_thai": self.trang_thai,
            "ghi_chu": self.ghi_chu or "",
            "ngay_dat": self.ngay_dat.strftime("%Y-%m-%d %H:%M"),
        }


class StockReceipt(db.Model):
    __tablename__ = "phieu_nhap"

    id = db.Column(db.Integer, primary_key=True)
    ma_phieu = db.Column(db.String(30), unique=True, nullable=False)
    nha_cung_cap = db.Column(db.String(150), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey("san_pham_ao_dai.id"), nullable=False)
    so_luong_nhap = db.Column(db.Integer, nullable=False)
    don_gia_nhap = db.Column(db.Float, nullable=False)
    tong_tien = db.Column(db.Float, nullable=False)
    ghi_chu = db.Column(db.Text, nullable=True)
    ngay_nhap = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    san_pham = db.relationship("AoDaiProduct", backref="phieu_nhaps")

    def to_dict(self):
        return {
            "id": self.id,
            "ma_phieu": self.ma_phieu,
            "nha_cung_cap": self.nha_cung_cap,
            "product_id": self.product_id,
            "ma_sp": self.san_pham.ma_sp if self.san_pham else "",
            "ten_sp": self.san_pham.ten_sp if self.san_pham else "",
            "so_luong_nhap": self.so_luong_nhap,
            "don_gia_nhap": self.don_gia_nhap,
            "tong_tien": self.tong_tien,
            "ghi_chu": self.ghi_chu or "",
            "ngay_nhap": self.ngay_nhap.strftime("%Y-%m-%d %H:%M"),
        }


# =========================================================
# AUTH & PERMISSION HELPERS
# =========================================================

@login_manager.user_loader
def load_user(user_id):
    try:
        return db.session.get(User, int(user_id))
    except (TypeError, ValueError):
        return None


@login_manager.unauthorized_handler
def unauthorized():
    return jsonify({"success": False, "message": "Vui lòng đăng nhập để sử dụng."}), 401


def permission_required(permission: str):
    def decorator(fn):
        @wraps(fn)
        @login_required
        def wrapper(*args, **kwargs):
            if not current_user.has_permission(permission):
                return jsonify({"success": False, "message": "Bạn không có quyền thực hiện thao tác này."}), 403
            return fn(*args, **kwargs)
        return wrapper
    return decorator


def json_body():
    return request.get_json(silent=True) or {}


def count_active_admins() -> int:
    return User.query.filter_by(role="admin", is_active_account=True).count()


# =========================================================
# FRONTEND SPA (GIAO DIỆN TRANG WEB HOÀN CHỈNH)
# =========================================================

HTML_PAGE = """<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Hệ Thống Quản Lý Cửa Hàng Áo Dài</title>
  <style>
    :root {
      --bg: #f6f3ef;
      --card: #ffffff;
      --primary: #8b1e3f;
      --primary-dark: #68132d;
      --accent: #c59b6d;
      --text: #1f2937;
      --muted: #6b7280;
      --border: #e5e7eb;
      --danger: #dc2626;
      --warn: #d97706;
      --ok: #15803d;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; font-family: "Segoe UI", Tahoma, sans-serif; }
    body { background: var(--bg); color: var(--text); }
    header {
      background: linear-gradient(135deg, var(--primary), var(--primary-dark));
      color: #fff; padding: 16px 28px; display: flex; justify-content: space-between; align-items: center;
      box-shadow: 0 2px 10px rgba(0,0,0,.12);
    }
    header h1 { font-size: 20px; letter-spacing: .3px; }
    header .sub { font-size: 12px; color: #fde68a; }
    .btn {
      border: none; border-radius: 8px; padding: 8px 14px; cursor: pointer; font-weight: 600; font-size: 13px;
      transition: .15s; background: var(--primary); color: #fff;
    }
    .btn:hover { background: var(--primary-dark); }
    .btn.secondary { background: #e5e7eb; color: #111827; }
    .btn.secondary:hover { background: #d1d5db; }
    .btn.danger { background: var(--danger); color: #fff; }
    .btn.sm { padding: 5px 10px; font-size: 12px; }
    .container { max-width: 1280px; margin: 22px auto; padding: 0 18px; }
    .card {
      background: var(--card); border-radius: 12px; padding: 18px; border: 1px solid var(--border);
      box-shadow: 0 1px 4px rgba(0,0,0,.04); margin-bottom: 18px;
    }
    .login-box { max-width: 400px; margin: 60px auto; }
    .form-group { margin-bottom: 12px; }
    label { display: block; font-size: 13px; font-weight: 600; margin-bottom: 4px; color: #374151; }
    input, select, textarea {
      width: 100%; padding: 8px 10px; border: 1px solid #d1d5db; border-radius: 8px; font-size: 14px;
    }
    .tabs { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 18px; }
    .tab {
      padding: 9px 15px; border-radius: 999px; border: 1px solid var(--border); background: #fff;
      cursor: pointer; font-weight: 600; font-size: 13px; color: #374151;
    }
    .tab.active { background: var(--primary); color: #fff; border-color: var(--primary); }
    .grid-4 { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 14px; margin-bottom: 18px; }
    .kpi .num { font-size: 24px; font-weight: 700; color: var(--primary); margin-top: 6px; }
    .grid-2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(340px, 1fr)); gap: 16px; }
    table { width: 100%; border-collapse: collapse; font-size: 13px; margin-top: 10px; }
    th, td { padding: 9px 10px; border-bottom: 1px solid var(--border); text-align: left; }
    th { background: #faf7f4; font-weight: 700; color: #374151; }
    .badge { padding: 3px 8px; border-radius: 999px; font-size: 11px; font-weight: 700; display: inline-block; }
    .badge.ok { background: #dcfce7; color: var(--ok); }
    .badge.warn { background: #fef3c7; color: var(--warn); }
    .badge.danger { background: #fee2e2; color: var(--danger); }
    .toast {
      position: fixed; right: 20px; bottom: 20px; background: #111827; color: #fff; padding: 12px 16px;
      border-radius: 10px; font-size: 13px; z-index: 999; display: none; box-shadow: 0 6px 20px rgba(0,0,0,.2);
    }
    .hidden { display: none !important; }
    .row-actions { display: flex; gap: 6px; flex-wrap: wrap; }
  </style>
</head>
<body>
  <header>
    <div>
      <h1>HỆ THỐNG QUẢN LÝ CỬA HÀNG ÁO DÀI</h1>
      <div class="sub">Quản lý sản phẩm • Nhập hàng & Cảnh báo tồn kho • Khách hàng • Đơn hàng • Phân quyền</div>
    </div>
    <div id="userBar" class="hidden" style="display:flex;align-items:center;gap:12px;">
      <span id="userInfo" style="font-size:13px;"></span>
      <button class="btn secondary sm" onclick="logout()">Đăng xuất</button>
    </div>
  </header>

  <div class="container">
    <!-- MÀN HÌNH ĐĂNG NHẬP -->
    <div id="loginView" class="card login-box">
      <h2 style="margin-bottom:12px;color:var(--primary);">Đăng nhập hệ thống</h2>
      <div class="form-group">
        <label>Tên đăng nhập</label>
        <input id="loginUser" value="admin" placeholder="admin / manager / staff" />
      </div>
      <div class="form-group">
        <label>Mật khẩu</label>
        <input id="loginPass" type="password" value="Admin@123" />
      </div>
      <button class="btn" style="width:100%;" onclick="login()">Đăng nhập</button>
      <p style="margin-top:12px;font-size:12px;color:var(--muted);">
        Tài khoản mẫu: <b>admin</b> / <b>Admin@123</b> | <b>manager</b> / <b>Manager@123</b> | <b>staff</b> / <b>Staff@123</b>
      </p>
    </div>

    <!-- MÀN HÌNH CHÍNH -->
    <div id="appView" class="hidden">
      <div class="tabs" id="tabBar">
        <button class="tab active" data-tab="dashboard" onclick="switchTab('dashboard')">Tổng quan & Cảnh báo</button>
        <button class="tab" data-tab="products" onclick="switchTab('products')">Sản phẩm Áo dài</button>
        <button class="tab" data-tab="stock" onclick="switchTab('stock')">Nhập hàng & Kho</button>
        <button class="tab" data-tab="customers" onclick="switchTab('customers')">Khách hàng</button>
        <button class="tab" data-tab="orders" onclick="switchTab('orders')">Đơn hàng</button>
        <button class="tab" data-tab="users" id="tabUsers" onclick="switchTab('users')">Tài khoản</button>
      </div>

      <!-- TAB 1: TỔNG QUAN & CẢNH BÁO -->
      <section id="sec-dashboard">
        <div class="grid-4" id="kpiGrid"></div>
        <div class="card">
          <h3>Cảnh báo tồn kho thấp / hết hàng</h3>
          <table>
            <thead>
              <tr><th>Mã SP</th><th>Tên áo dài</th><th>Size/Màu</th><th>Tồn</th><th>Tối thiểu</th><th>Gợi ý nhập</th><th>Trạng thái</th><th>Cập nhật ngưỡng</th></tr>
            </thead>
            <tbody id="alertTable"></tbody>
          </table>
        </div>
      </section>

      <!-- TAB 2: SẢN PHẨM -->
      <section id="sec-products" class="hidden">
        <div class="grid-2">
          <div class="card">
            <h3 id="prodFormTitle">Thêm sản phẩm áo dài</h3>
            <input type="hidden" id="prodId" />
            <div class="form-group"><label>Mã SP</label><input id="pMaSP" placeholder="AD004" /></div>
            <div class="form-group"><label>Tên áo dài</label><input id="pTenSP" placeholder="Áo dài gấm hoa sen" /></div>
            <div class="form-group"><label>Loại sản phẩm</label><input id="pLoaiSP" value="Áo dài cách tân" /></div>
            <div class="form-group"><label>Chất liệu</label><input id="pChatLieu" value="Gấm Thái Tuấn" /></div>
            <div class="form-group"><label>Kích cỡ</label><input id="pKichCo" value="M" /></div>
            <div class="form-group"><label>Màu sắc</label><input id="pMauSac" value="Hồng phấn" /></div>
            <div class="form-group"><label>Giá bán (VNĐ)</label><input id="pGiaBan" type="number" step="1000" value="1250000" /></div>
            <div class="form-group"><label>Số lượng tồn</label><input id="pTon" type="number" value="10" /></div>
            <div class="form-group"><label>Ngưỡng tối thiểu</label><input id="pNguong" type="number" value="5" /></div>
            <div class="form-group"><label>Trạng thái</label>
              <select id="pTrangThai">
                <option value="Đang kinh doanh">Đang kinh doanh</option>
                <option value="Ngừng kinh doanh">Ngừng kinh doanh</option>
              </select>
            </div>
            <div class="form-group"><label>Mô tả</label><textarea id="pMoTa" rows="2"></textarea></div>
            <div class="row-actions">
              <button class="btn" onclick="saveProduct()">Lưu sản phẩm</button>
              <button class="btn secondary" onclick="resetProductForm()">Làm mới</button>
            </div>
          </div>
          <div class="card">
            <h3>Danh sách áo dài</h3>
            <input id="prodSearch" placeholder="Tìm theo mã hoặc tên áo dài..." oninput="loadProducts()" style="margin-bottom:10px;" />
            <table>
              <thead><tr><th>Mã</th><th>Tên SP</th><th>Size/Màu</th><th>Giá bán</th><th>Tồn</th><th>Thao tác</th></tr></thead>
              <tbody id="productTable"></tbody>
            </table>
          </div>
        </div>
      </section>

      <!-- TAB 3: NHẬP HÀNG & KHO -->
      <section id="sec-stock" class="hidden">
        <div class="grid-2">
          <div class="card">
            <h3>Lập phiếu nhập hàng vào kho</h3>
            <div class="form-group"><label>Mã phiếu</label><input id="rMaPhieu" placeholder="PN2026120701" /></div>
            <div class="form-group"><label>Nhà cung cấp</label><input id="rNCC" placeholder="Xưởng Lụa Huế" /></div>
            <div class="form-group"><label>Sản phẩm áo dài</label><select id="rProduct"></select></div>
            <div class="form-group"><label>Số lượng nhập</label><input id="rSL" type="number" min="1" value="5" /></div>
            <div class="form-group"><label>Đơn giá nhập (VNĐ)</label><input id="rGia" type="number" min="0" step="1000" value="800000" /></div>
            <div class="form-group"><label>Ghi chú</label><input id="rGhiChu" /></div>
            <button class="btn" onclick="createReceipt()">Xác nhận nhập kho</button>
          </div>
          <div class="card">
            <h3>Lịch sử phiếu nhập</h3>
            <table>
              <thead><tr><th>Mã phiếu</th><th>NCC</th><th>Sản phẩm</th><th>SL</th><th>Tổng tiền</th><th>Ngày</th></tr></thead>
              <tbody id="receiptTable"></tbody>
            </table>
          </div>
        </div>
      </section>

      <!-- TAB 4: KHÁCH HÀNG -->
      <section id="sec-customers" class="hidden">
        <div class="grid-2">
          <div class="card">
            <h3>Thêm khách hàng</h3>
            <div class="form-group"><label>Mã KH</label><input id="cMaKH" placeholder="KH003" /></div>
            <div class="form-group"><label>Họ tên</label><input id="cHoTen" placeholder="Trần Minh Anh" /></div>
            <div class="form-group"><label>Số điện thoại</label><input id="cSDT" placeholder="0905123456" /></div>
            <div class="form-group"><label>Email</label><input id="cEmail" placeholder="anh@example.com" /></div>
            <div class="form-group"><label>Địa chỉ</label><input id="cDiaChi" placeholder="TP. Huế" /></div>
            <button class="btn" onclick="createCustomer()">Lưu khách hàng</button>
          </div>
          <div class="card">
            <h3>Danh sách khách hàng</h3>
            <table>
              <thead><tr><th>Mã KH</th><th>Họ tên</th><th>SĐT</th><th>Địa chỉ</th></tr></thead>
              <tbody id="customerTable"></tbody>
            </table>
          </div>
        </div>
      </section>

      <!-- TAB 5: ĐƠN HÀNG -->
      <section id="sec-orders" class="hidden">
        <div class="grid-2">
          <div class="card">
            <h3>Tạo đơn hàng mới</h3>
            <div class="form-group"><label>Mã đơn hàng</label><input id="oMaDH" placeholder="DH2026120701" /></div>
            <div class="form-group"><label>Khách hàng</label><select id="oCustomer"></select></div>
            <div class="form-group"><label>Sản phẩm áo dài</label><select id="oProduct"></select></div>
            <div class="form-group"><label>Số lượng</label><input id="oSL" type="number" min="1" value="1" /></div>
            <div class="form-group"><label>Giảm giá (VNĐ)</label><input id="oGiamGia" type="number" min="0" step="1000" value="0" /></div>
            <div class="form-group"><label>SĐT nhận hàng</label><input id="oSDT" placeholder="0905123456" /></div>
            <div class="form-group"><label>Địa chỉ giao hàng</label><input id="oDiaChi" placeholder="Số 10 Lê Lợi, Huế" /></div>
            <div class="form-group"><label>Ghi chú</label><input id="oGhiChu" /></div>
            <button class="btn" onclick="createOrder()">Tạo đơn hàng</button>
          </div>
          <div class="card">
            <h3>Danh sách đơn hàng</h3>
            <table>
              <thead><tr><th>Mã ĐH</th><th>Khách</th><th>Sản phẩm</th><th>Thanh toán</th><th>Trạng thái</th><th>Cập nhật</th></tr></thead>
              <tbody id="orderTable"></tbody>
            </table>
          </div>
        </div>
      </section>

      <!-- TAB 6: TÀI KHOẢN (ADMIN) -->
      <section id="sec-users" class="hidden">
        <div class="grid-2">
          <div class="card">
            <h3>Tạo tài khoản nhân viên</h3>
            <div class="form-group"><label>Tên đăng nhập</label><input id="uUsername" /></div>
            <div class="form-group"><label>Họ và tên</label><input id="uFullName" /></div>
            <div class="form-group"><label>Mật khẩu (>= 8 ký tự)</label><input id="uPassword" type="password" /></div>
            <div class="form-group"><label>Vai trò</label>
              <select id="uRole">
                <option value="employee">Nhân viên</option>
                <option value="manager">Quản lý</option>
                <option value="admin">Quản trị viên</option>
              </select>
            </div>
            <button class="btn" onclick="createUser()">Tạo tài khoản</button>
          </div>
          <div class="card">
            <h3>Danh sách tài khoản</h3>
            <table>
              <thead><tr><th>ID</th><th>Username</th><th>Họ tên</th><th>Vai trò</th><th>Trạng thái</th><th>Thao tác</th></tr></thead>
              <tbody id="userTable"></tbody>
            </table>
          </div>
        </div>
      </section>
    </div>
  </div>

  <div id="toast" class="toast"></div>

  <script>
    let currentUser = null;
    let productsCache = [];
    let customersCache = [];

    function toast(msg, isErr = false) {
      const el = document.getElementById("toast");
      el.textContent = msg;
      el.style.background = isErr ? "#991b1b" : "#111827";
      el.style.display = "block";
      clearTimeout(window._t);
      window._t = setTimeout(() => { el.style.display = "none"; }, 3200);
    }

    function fmtMoney(v) {
      return Number(v || 0).toLocaleString("vi-VN") + " đ";
    }

    async function api(url, method = "GET", body = null) {
      const opts = { method, headers: { "Content-Type": "application/json" } };
      if (body !== null) opts.body = JSON.stringify(body);
      const res = await fetch(url, opts);
      const data = await res.json();
      if (!res.ok) throw new Error(data.message || "Có lỗi xảy ra");
      return data;
    }

    async function checkAuth() {
      const res = await fetch("/api/auth/me");
      if (res.ok) {
        const d = await res.json();
        onLoggedIn(d.user);
      } else {
        document.getElementById("loginView").classList.remove("hidden");
        document.getElementById("appView").classList.add("hidden");
      }
    }

    async function login() {
      try {
        const d = await api("/api/auth/login", "POST", {
          username: document.getElementById("loginUser").value,
          password: document.getElementById("loginPass").value,
        });
        toast(d.message);
        onLoggedIn(d.user);
      } catch (e) { toast(e.message, true); }
    }

    async function logout() {
      await api("/api/auth/logout", "POST");
      currentUser = null;
      document.getElementById("userBar").classList.add("hidden");
      document.getElementById("appView").classList.add("hidden");
      document.getElementById("loginView").classList.remove("hidden");
    }

    function onLoggedIn(user) {
      currentUser = user;
      document.getElementById("loginView").classList.add("hidden");
      document.getElementById("appView").classList.remove("hidden");
      document.getElementById("userBar").classList.remove("hidden");
      document.getElementById("userInfo").textContent = `${user.full_name} (${user.role_name})`;
      document.getElementById("tabUsers").classList.toggle("hidden", user.role !== "admin");
      switchTab("dashboard");
    }

    function switchTab(tab) {
      document.querySelectorAll(".tab").forEach(b => b.classList.toggle("active", b.dataset.tab === tab));
      ["dashboard", "products", "stock", "customers", "orders", "users"].forEach(s => {
        document.getElementById("sec-" + s).classList.toggle("hidden", s !== tab);
      });
      if (tab === "dashboard") loadDashboard();
      if (tab === "products") loadProducts();
      if (tab === "stock") { loadProducts().then(fillSelects); loadReceipts(); }
      if (tab === "customers") loadCustomers();
      if (tab === "orders") { Promise.all([loadProducts(), loadCustomers()]).then(fillSelects); loadOrders(); }
      if (tab === "users") loadUsers();
    }

    function fillSelects() {
      const pSel1 = document.getElementById("rProduct");
      const pSel2 = document.getElementById("oProduct");
      const optsP = productsCache.map(p => `<option value="${p.id}">${p.ma_sp} - ${p.ten_sp} (${p.kich_co}/${p.mau_sac}, tồn: ${p.so_luong_ton})</option>`).join("");
      if (pSel1) pSel1.innerHTML = optsP;
      if (pSel2) pSel2.innerHTML = optsP;

      const cSel = document.getElementById("oCustomer");
      if (cSel) {
        cSel.innerHTML = customersCache.map(c => `<option value="${c.id}">${c.ma_kh} - ${c.ho_ten} (${c.so_dien_thoai})</option>`).join("");
      }
    }

    async function loadDashboard() {
      try {
        const d = await api("/api/dashboard");
        const k = d.kpi;
        document.getElementById("kpiGrid").innerHTML = `
          <div class="card kpi"><div>Mẫu áo dài</div><div class="num">${k.total_products}</div></div>
          <div class="card kpi"><div>Tổng tồn kho</div><div class="num">${k.total_stock}</div></div>
          <div class="card kpi"><div>Cảnh báo tồn thấp</div><div class="num" style="color:var(--warn)">${k.low_stock_count}</div></div>
          <div class="card kpi"><div>Doanh thu hoàn thành</div><div class="num" style="color:var(--ok)">${fmtMoney(k.revenue)}</div></div>
        `;
        document.getElementById("alertTable").innerHTML = d.alerts.length ? d.alerts.map(a => `
          <tr>
            <td>${a.ma_sp}</td>
            <td>${a.ten_sp}</td>
            <td>${a.kich_co} / ${a.mau_sac}</td>
            <td><b>${a.so_luong_ton}</b></td>
            <td>${a.nguong_toi_thieu}</td>
            <td>+${a.goi_y_nhap}</td>
            <td><span class="badge ${a.so_luong_ton === 0 ? "danger" : "warn"}">${a.trang_thai_ton}</span></td>
            <td><input type="number" min="0" value="${a.nguong_toi_thieu}" style="width:70px" onchange="updateThreshold(${a.id}, this.value)" /></td>
          </tr>
        `).join("") : `<tr><td colspan="8">Không có sản phẩm nào dưới ngưỡng tồn kho tối thiểu.</td></tr>`;
      } catch (e) { toast(e.message, true); }
    }

    async function updateThreshold(id, val) {
      try {
        await api(`/api/products/${id}/threshold`, "PUT", { nguong_toi_thieu: parseInt(val, 10) });
        toast("Đã cập nhật ngưỡng tối thiểu");
        loadDashboard();
      } catch (e) { toast(e.message, true); }
    }

    async function loadProducts() {
      try {
        const q = encodeURIComponent(document.getElementById("prodSearch")?.value || "");
        const d = await api(`/api/products?q=${q}`);
        productsCache = d.products;
        document.getElementById("productTable").innerHTML = productsCache.map(p => `
          <tr>
            <td>${p.ma_sp}</td>
            <td>${p.ten_sp}</td>
            <td>${p.kich_co} / ${p.mau_sac}</td>
            <td>${fmtMoney(p.gia_ban)}</td>
            <td><span class="badge ${p.can_canh_bao ? "warn" : "ok"}">${p.so_luong_ton}</span></td>
            <td class="row-actions">
              <button class="btn secondary sm" onclick='editProduct(${JSON.stringify(p)})'>Sửa</button>
              <button class="btn danger sm" onclick="deleteProduct(${p.id})">Xóa</button>
            </td>
          </tr>
        `).join("");
      } catch (e) { toast(e.message, true); }
    }

    function editProduct(p) {
      document.getElementById("prodFormTitle").textContent = "Cập nhật sản phẩm #" + p.ma_sp;
      document.getElementById("prodId").value = p.id;
      document.getElementById("pMaSP").value = p.ma_sp;
      document.getElementById("pTenSP").value = p.ten_sp;
      document.getElementById("pLoaiSP").value = p.loai_sp;
      document.getElementById("pChatLieu").value = p.chat_lieu;
      document.getElementById("pKichCo").value = p.kich_co;
      document.getElementById("pMauSac").value = p.mau_sac;
      document.getElementById("pGiaBan").value = p.gia_ban;
      document.getElementById("pTon").value = p.so_luong_ton;
      document.getElementById("pNguong").value = p.nguong_toi_thieu;
      document.getElementById("pTrangThai").value = p.trang_thai;
      document.getElementById("pMoTa").value = p.mo_ta;
    }

    function resetProductForm() {
      document.getElementById("prodFormTitle").textContent = "Thêm sản phẩm áo dài";
      document.getElementById("prodId").value = "";
      ["pMaSP", "pTenSP", "pMoTa"].forEach(id => document.getElementById(id).value = "");
    }

    async function saveProduct() {
      const id = document.getElementById("prodId").value;
      const payload = {
        ma_sp: document.getElementById("pMaSP").value,
        ten_sp: document.getElementById("pTenSP").value,
        loai_sp: document.getElementById("pLoaiSP").value,
        chat_lieu: document.getElementById("pChatLieu").value,
        kich_co: document.getElementById("pKichCo").value,
        mau_sac: document.getElementById("pMauSac").value,
        gia_ban: parseFloat(document.getElementById("pGiaBan").value),
        so_luong_ton: parseInt(document.getElementById("pTon").value, 10),
        nguong_toi_thieu: parseInt(document.getElementById("pNguong").value, 10),
        trang_thai: document.getElementById("pTrangThai").value,
        mo_ta: document.getElementById("pMoTa").value,
      };
      try {
        if (id) await api(`/api/products/${id}`, "PUT", payload);
        else await api("/api/products", "POST", payload);
        toast("Đã lưu sản phẩm");
        resetProductForm();
        loadProducts();
      } catch (e) { toast(e.message, true); }
    }

    async function deleteProduct(id) {
      try {
        await api(`/api/products/${id}`, "DELETE");
        toast("Đã xóa sản phẩm");
        loadProducts();
      } catch (e) { toast(e.message, true); }
    }

    async function loadReceipts() {
      try {
        const d = await api("/api/stock-receipts");
        document.getElementById("receiptTable").innerHTML = d.receipts.map(r => `
          <tr><td>${r.ma_phieu}</td><td>${r.nha_cung_cap}</td><td>${r.ten_sp}</td><td>+${r.so_luong_nhap}</td><td>${fmtMoney(r.tong_tien)}</td><td>${r.ngay_nhap}</td></tr>
        `).join("");
      } catch (e) { toast(e.message, true); }
    }

    async function createReceipt() {
      try {
        await api("/api/stock-receipts", "POST", {
          ma_phieu: document.getElementById("rMaPhieu").value,
          nha_cung_cap: document.getElementById("rNCC").value,
          product_id: parseInt(document.getElementById("rProduct").value, 10),
          so_luong_nhap: parseInt(document.getElementById("rSL").value, 10),
          don_gia_nhap: parseFloat(document.getElementById("rGia").value),
          ghi_chu: document.getElementById("rGhiChu").value,
        });
        toast("Đã nhập hàng và cập nhật tồn kho");
        await loadProducts();
        fillSelects();
        loadReceipts();
      } catch (e) { toast(e.message, true); }
    }

    async function loadCustomers() {
      try {
        const d = await api("/api/customers");
        customersCache = d.customers;
        document.getElementById("customerTable").innerHTML = customersCache.map(c => `
          <tr><td>${c.ma_kh}</td><td>${c.ho_ten}</td><td>${c.so_dien_thoai}</td><td>${c.dia_chi}</td></tr>
        `).join("");
      } catch (e) { toast(e.message, true); }
    }

    async function createCustomer() {
      try {
        await api("/api/customers", "POST", {
          ma_kh: document.getElementById("cMaKH").value,
          ho_ten: document.getElementById("cHoTen").value,
          so_dien_thoai: document.getElementById("cSDT").value,
          email: document.getElementById("cEmail").value,
          dia_chi: document.getElementById("cDiaChi").value,
        });
        toast("Đã thêm khách hàng");
        loadCustomers();
      } catch (e) { toast(e.message, true); }
    }

    async function loadOrders() {
      try {
        const d = await api("/api/orders");
        const opts = ["Chờ xác nhận", "Đã xác nhận", "Đang chuẩn bị hàng", "Đang giao hàng", "Hoàn thành", "Đã hủy"];
        document.getElementById("orderTable").innerHTML = d.orders.map(o => `
          <tr>
            <td>${o.ma_don_hang}</td>
            <td>${o.ten_khach_hang}</td>
            <td>${o.ten_sp} (x${o.so_luong})</td>
            <td>${fmtMoney(o.thanh_toan)}</td>
            <td><span class="badge ok">${o.trang_thai}</span></td>
            <td>
              <select onchange="updateOrderStatus(${o.id}, this.value)">
                ${opts.map(st => `<option value="${st}" ${st === o.trang_thai ? "selected" : ""}>${st}</option>`).join("")}
              </select>
            </td>
          </tr>
        `).join("");
      } catch (e) { toast(e.message, true); }
    }

    async function createOrder() {
      try {
        await api("/api/orders", "POST", {
          ma_don_hang: document.getElementById("oMaDH").value,
          khach_hang_id: parseInt(document.getElementById("oCustomer").value, 10),
          product_id: parseInt(document.getElementById("oProduct").value, 10),
          so_luong: parseInt(document.getElementById("oSL").value, 10),
          giam_gia: parseFloat(document.getElementById("oGiamGia").value || 0),
          so_dien_thoai_nhan: document.getElementById("oSDT").value,
          dia_chi_giao: document.getElementById("oDiaChi").value,
          ghi_chu: document.getElementById("oGhiChu").value,
        });
        toast("Đã tạo đơn hàng và trừ tồn kho");
        await loadProducts();
        fillSelects();
        loadOrders();
      } catch (e) { toast(e.message, true); }
    }

    async function updateOrderStatus(id, trang_thai) {
      try {
        await api(`/api/orders/${id}/status`, "PUT", { trang_thai });
        toast("Đã cập nhật trạng thái đơn hàng");
        loadOrders();
      } catch (e) { toast(e.message, true); }
    }

    async function loadUsers() {
      try {
        const d = await api("/api/admin/users");
        document.getElementById("userTable").innerHTML = d.users.map(u => `
          <tr>
            <td>${u.id}</td><td>${u.username}</td><td>${u.full_name}</td><td>${u.role_name}</td>
            <td><span class="badge ${u.is_active ? "ok" : "danger"}">${u.is_active ? "Hoạt động" : "Đã khóa"}</span></td>
            <td><button class="btn secondary sm" onclick="toggleUserStatus(${u.id}, ${!u.is_active})">${u.is_active ? "Khóa" : "Mở"}</button></td>
          </tr>
        `).join("");
      } catch (e) { toast(e.message, true); }
    }

    async function createUser() {
      try {
        await api("/api/admin/users", "POST", {
          username: document.getElementById("uUsername").value,
          full_name: document.getElementById("uFullName").value,
          password: document.getElementById("uPassword").value,
          role: document.getElementById("uRole").value,
        });
        toast("Đã tạo tài khoản");
        loadUsers();
      } catch (e) { toast(e.message, true); }
    }

    async function toggleUserStatus(id, active) {
      try {
        await api(`/api/admin/users/${id}/status`, "PUT", { active });
        toast("Đã cập nhật trạng thái tài khoản");
        loadUsers();
      } catch (e) { toast(e.message, true); }
    }

    checkAuth();
  </script>
</body>
</html>
"""


@app.get("/")
def index():
    return render_template_string(HTML_PAGE)


# =========================================================
# AUTH ROUTES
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
# DASHBOARD & LOW STOCK ALERTS
# =========================================================

@app.get("/api/dashboard")
@login_required
def api_dashboard():
    products = AoDaiProduct.query.all()
    orders = Order.query.all()
    alerts = [p.to_dict() for p in products if p.can_canh_bao]
    revenue = sum(o.thanh_toan for o in orders if o.trang_thai != "Đã hủy")
    return jsonify({
        "success": True,
        "kpi": {
            "total_products": len(products),
            "total_stock": sum(p.so_luong_ton for p in products),
            "low_stock_count": len(alerts),
            "revenue": revenue,
        },
        "alerts": alerts,
    })


# =========================================================
# PRODUCTS CRUD & THRESHOLD
# =========================================================

@app.get("/api/products")
@login_required
def api_get_products():
    q = (request.args.get("q") or "").strip().lower()
    query = AoDaiProduct.query.order_by(AoDaiProduct.id.asc())
    items = query.all()
    if q:
        items = [p for p in items if q in p.ma_sp.lower() or q in p.ten_sp.lower()]
    return jsonify({"success": True, "products": [p.to_dict() for p in items]})


@app.post("/api/products")
@permission_required("manage_products")
def api_create_product():
    data = json_body()
    ma_sp = (data.get("ma_sp") or "").strip().upper()
    ten_sp = (data.get("ten_sp") or "").strip()
    if not ma_sp or not ten_sp:
        return jsonify({"success": False, "message": "Mã sản phẩm và tên sản phẩm không được để trống."}), 400
    if AoDaiProduct.query.filter_by(ma_sp=ma_sp).first():
        return jsonify({"success": False, "message": f"Mã sản phẩm '{ma_sp}' đã tồn tại."}), 409

    try:
        gia_ban = float(data.get("gia_ban", 0))
        so_luong_ton = int(data.get("so_luong_ton", 0))
        nguong_toi_thieu = int(data.get("nguong_toi_thieu", 5))
    except (TypeError, ValueError):
        return jsonify({"success": False, "message": "Giá bán, số lượng tồn và ngưỡng tối thiểu phải hợp lệ."}), 400

    if gia_ban <= 0 or so_luong_ton < 0 or nguong_toi_thieu < 0:
        return jsonify({"success": False, "message": "Giá bán phải > 0 và số lượng/ngưỡng không được âm."}), 400

    prod = AoDaiProduct(
        ma_sp=ma_sp,
        ten_sp=ten_sp,
        loai_sp=(data.get("loai_sp") or "Áo dài truyền thống").strip(),
        chat_lieu=(data.get("chat_lieu") or "Lụa").strip(),
        kich_co=(data.get("kich_co") or "M").strip().upper(),
        mau_sac=(data.get("mau_sac") or "Đỏ").strip(),
        gia_ban=gia_ban,
        so_luong_ton=so_luong_ton,
        nguong_toi_thieu=nguong_toi_thieu,
        trang_thai=data.get("trang_thai") or "Đang kinh doanh",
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
    if "ten_sp" in data and data["ten_sp"].strip():
        prod.ten_sp = data["ten_sp"].strip()
    if "loai_sp" in data:
        prod.loai_sp = (data["loai_sp"] or "").strip()
    if "chat_lieu" in data:
        prod.chat_lieu = (data["chat_lieu"] or "").strip()
    if "kich_co" in data:
        prod.kich_co = (data["kich_co"] or "").strip().upper()
    if "mau_sac" in data:
        prod.mau_sac = (data["mau_sac"] or "").strip()
    if "gia_ban" in data and float(data["gia_ban"]) > 0:
        prod.gia_ban = float(data["gia_ban"])
    if "so_luong_ton" in data and int(data["so_luong_ton"]) >= 0:
        prod.so_luong_ton = int(data["so_luong_ton"])
    if "nguong_toi_thieu" in data and int(data["nguong_toi_thieu"]) >= 0:
        prod.nguong_toi_thieu = int(data["nguong_toi_thieu"])
    if "trang_thai" in data:
        prod.trang_thai = data["trang_thai"]
    if "mo_ta" in data:
        prod.mo_ta = (data["mo_ta"] or "").strip()

    db.session.commit()
    return jsonify({"success": True, "product": prod.to_dict()})


@app.put("/api/products/<int:prod_id>/threshold")
@permission_required("manage_inventory")
def api_update_threshold(prod_id):
    prod = db.session.get(AoDaiProduct, prod_id)
    if not prod:
        return jsonify({"success": False, "message": "Không tìm thấy sản phẩm."}), 404
    val = int(json_body().get("nguong_toi_thieu", -1))
    if val < 0:
        return jsonify({"success": False, "message": "Ngưỡng tồn kho tối thiểu không được âm."}), 400
    prod.nguong_toi_thieu = val
    db.session.commit()
    return jsonify({"success": True, "product": prod.to_dict()})


@app.delete("/api/products/<int:prod_id>")
@permission_required("manage_products")
def api_delete_product(prod_id):
    prod = db.session.get(AoDaiProduct, prod_id)
    if not prod:
        return jsonify({"success": False, "message": "Không tìm thấy sản phẩm."}), 404
    if prod.don_hangs or prod.phieu_nhaps:
        return jsonify({"success": False, "message": "Không thể xóa sản phẩm đã có đơn hàng hoặc phiếu nhập."}), 400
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
    ma_phieu = (data.get("ma_phieu") or "").strip().upper()
    nha_cung_cap = (data.get("nha_cung_cap") or "").strip()
    product_id = data.get("product_id")
    if not ma_phieu or not nha_cung_cap or not product_id:
        return jsonify({"success": False, "message": "Thiếu mã phiếu, nhà cung cấp hoặc sản phẩm."}), 400
    if StockReceipt.query.filter_by(ma_phieu=ma_phieu).first():
        return jsonify({"success": False, "message": f"Mã phiếu '{ma_phieu}' đã tồn tại."}), 409

    prod = db.session.get(AoDaiProduct, int(product_id))
    if not prod:
        return jsonify({"success": False, "message": "Không tìm thấy sản phẩm."}), 404

    sl = int(data.get("so_luong_nhap", 0))
    don_gia = float(data.get("don_gia_nhap", 0))
    if sl <= 0 or don_gia < 0:
        return jsonify({"success": False, "message": "Số lượng nhập phải > 0 và đơn giá không được âm."}), 400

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
    rows = Customer.query.order_by(Customer.id.desc()).all()
    return jsonify({"success": True, "customers": [c.to_dict() for c in rows]})


@app.post("/api/customers")
@permission_required("manage_customers")
def api_create_customer():
    data = json_body()
    ma_kh = (data.get("ma_kh") or "").strip().upper()
    ho_ten = (data.get("ho_ten") or "").strip()
    if not ma_kh or not ho_ten:
        return jsonify({"success": False, "message": "Mã khách hàng và họ tên không được để trống."}), 400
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
# ORDERS (ĐƠN HÀNG)
# =========================================================

@app.get("/api/orders")
@login_required
def api_get_orders():
    rows = Order.query.order_by(Order.id.desc()).all()
    return jsonify({"success": True, "orders": [o.to_dict() for o in rows]})


@app.post("/api/orders")
@permission_required("manage_orders")
def api_create_order():
    data = json_body()
    ma_don_hang = (data.get("ma_don_hang") or "").strip().upper()
    khach_hang_id = data.get("khach_hang_id")
    product_id = data.get("product_id")
    dia_chi_giao = (data.get("dia_chi_giao") or "").strip()
    sdt_nhan = (data.get("so_dien_thoai_nhan") or "").strip()

    if not ma_don_hang or not khach_hang_id or not product_id or not dia_chi_giao or not sdt_nhan:
        return jsonify({"success": False, "message": "Vui lòng nhập đầy đủ thông tin đơn hàng."}), 400
    if Order.query.filter_by(ma_don_hang=ma_don_hang).first():
        return jsonify({"success": False, "message": f"Mã đơn hàng '{ma_don_hang}' đã tồn tại."}), 409

    cust = db.session.get(Customer, int(khach_hang_id))
    prod = db.session.get(AoDaiProduct, int(product_id))
    if not cust or not prod:
        return jsonify({"success": False, "message": "Khách hàng hoặc sản phẩm không tồn tại."}), 404

    sl = int(data.get("so_luong", 1))
    giam_gia = float(data.get("giam_gia", 0))
    if sl <= 0 or giam_gia < 0:
        return jsonify({"success": False, "message": "Số lượng phải > 0 và giảm giá không được âm."}), 400
    if prod.so_luong_ton < sl:
        return jsonify({"success": False, "message": f"Không đủ tồn kho (hiện còn {prod.so_luong_ton})."}), 400

    tong_tien = prod.gia_ban * sl
    if giam_gia > tong_tien:
        return jsonify({"success": False, "message": "Giảm giá không được lớn hơn tổng tiền."}), 400

    thanh_toan = tong_tien - giam_gia
    prod.so_luong_ton -= sl

    order = Order(
        ma_don_hang=ma_don_hang,
        khach_hang_id=cust.id,
        product_id=prod.id,
        so_luong=sl,
        tong_tien=tong_tien,
        giam_gia=giam_gia,
        thanh_toan=thanh_toan,
        dia_chi_giao=dia_chi_giao,
        so_dien_thoai_nhan=sdt_nhan,
        trang_thai="Chờ xác nhận",
        ghi_chu=(data.get("ghi_chu") or "").strip(),
    )
    db.session.add(order)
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

    if order.trang_thai != "Đã hủy" and new_status == "Đã hủy" and order.san_pham:
        order.san_pham.so_luong_ton += order.so_luong
    order.trang_thai = new_status
    db.session.commit()
    return jsonify({"success": True, "order": order.to_dict()})


# =========================================================
# ADMIN ACCOUNT MANAGEMENT
# =========================================================

@app.get("/api/admin/users")
@login_required
def api_get_users():
    if current_user.role != "admin":
        return jsonify({"success": False, "message": "Chỉ Admin mới có quyền xem danh sách tài khoản."}), 403
    users = User.query.order_by(User.id.asc()).all()
    return jsonify({"success": True, "users": [u.to_dict() for u in users]})


@app.post("/api/admin/users")
@login_required
def api_create_user():
    if current_user.role != "admin":
        return jsonify({"success": False, "message": "Chỉ Admin mới có quyền tạo tài khoản."}), 403
    data = json_body()
    username = (data.get("username") or "").strip().lower()
    full_name = (data.get("full_name") or "").strip()
    password = data.get("password") or ""
    role = data.get("role") or "employee"

    if not username or not full_name or len(password) < 8 or role not in ROLES:
        return jsonify({"success": False, "message": "Thông tin không hợp lệ (mật khẩu tối thiểu 8 ký tự)."}), 400
    if User.query.filter_by(username=username).first():
        return jsonify({"success": False, "message": "Tên đăng nhập đã tồn tại."}), 409

    u = User(username=username, full_name=full_name, role=role, is_active_account=True)
    u.set_password(password)
    db.session.add(u)
    db.session.commit()
    return jsonify({"success": True, "user": u.to_dict()}), 201


@app.put("/api/admin/users/<int:user_id>/status")
@login_required
def api_update_user_status(user_id):
    if current_user.role != "admin":
        return jsonify({"success": False, "message": "Chỉ Admin mới có quyền cập nhật trạng thái."}), 403
    u = db.session.get(User, user_id)
    if not u:
        return jsonify({"success": False, "message": "Không tìm thấy tài khoản."}), 404
    active = json_body().get("active")
    if not isinstance(active, bool):
        return jsonify({"success": False, "message": "Trạng thái phải là true/false."}), 400
    if u.id == current_user.id and not active:
        return jsonify({"success": False, "message": "Không thể tự khóa tài khoản đang đăng nhập."}), 400
    if u.role == "admin" and u.is_active_account and not active and count_active_admins() <= 1:
        return jsonify({"success": False, "message": "Không thể khóa Admin hoạt động cuối cùng."}), 400

    u.is_active_account = active
    db.session.commit()
    return jsonify({"success": True, "user": u.to_dict()})


# =========================================================
# SEED INITIAL DATA & RUN
# =========================================================

def seed_data():
    db.create_all()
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
        db.session.add_all([
            AoDaiProduct(
                ma_sp="AD001", ten_sp="Áo dài lụa tơ tằm Huế", loai_sp="Áo dài truyền thống",
                chat_lieu="Lụa tơ tằm", kich_co="M", mau_sac="Tím Huế",
                gia_ban=1450000, so_luong_ton=12, nguong_toi_thieu=5, mo_ta="Áo dài truyền thống mềm mại."
            ),
            AoDaiProduct(
                ma_sp="AD002", ten_sp="Áo dài cách tân thêu tay", loai_sp="Áo dài cách tân",
                chat_lieu="Đũi tơ", kich_co="S", mau_sac="Vàng nhạt",
                gia_ban=1150000, so_luong_ton=3, nguong_toi_thieu=5, mo_ta="Sắp hết size S."
            ),
            AoDaiProduct(
                ma_sp="AD003", ten_sp="Áo dài cưới gấm cao cấp", loai_sp="Áo dài cưới hỏi",
                chat_lieu="Gấm", kich_co="L", mau_sac="Đỏ son",
                gia_ban=2600000, so_luong_ton=0, nguong_toi_thieu=3, mo_ta="Đã hết hàng."
            ),
        ])

    if not Customer.query.first():
        db.session.add_all([
            Customer(ma_kh="KH001", ho_ten="Nguyễn Thị Lan", so_dien_thoai="0912345678", email="lan@example.com", dia_chi="Huế"),
            Customer(ma_kh="KH002", ho_ten="Lê Hoàng Hà", so_dien_thoai="0987654321", email="ha@example.com", dia_chi="Đà Nẵng"),
        ])

    db.session.commit()


with app.app_context():
    seed_data()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(
        host="0.0.0.0",
        port=port,
        debug=os.environ.get("FLASK_DEBUG", "false").lower() == "true"
    )
