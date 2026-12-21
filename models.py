from datetime import datetime, timezone
from datetime import datetime, timezone
from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import check_password_hash, generate_password_hash

db = SQLAlchemy()

from datetime import datetime, timezone

def utc_now_naive():
    return datetime.now(timezone.utc).replace(tzinfo=None)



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

PAYMENT_METHODS = [
    "Thanh toán khi nhận hàng (COD)",
    "Chuyển khoản ngân hàng",
    "Thanh toán tại cửa hàng",
]


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    full_name = db.Column(db.Unicode(100), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="employee")
    is_active_account = db.Column(db.Boolean, nullable=False, default=True)
<<<<<<< HEAD
    created_at = db.Column(db.DateTime, nullable=False, default=utc_now_naive)
=======
    last_login = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
>>>>>>> origin/main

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
            "permissions": sorted(ROLE_PERMISSIONS.get(self.role, set())),
            "is_active": self.is_active_account,
            "last_login": self.last_login.strftime("%d/%m/%Y %H:%M:%S") if self.last_login else None,
        }


class AoDaiProduct(db.Model):
    __tablename__ = "san_pham_ao_dai"

    id = db.Column(db.Integer, primary_key=True)
    ma_sp = db.Column(db.String(30), unique=True, nullable=False, index=True)
    ten_sp = db.Column(db.Unicode(150), nullable=False)
    loai_sp = db.Column(db.Unicode(80), nullable=False, default="Áo dài truyền thống")
    chat_lieu = db.Column(db.Unicode(80), nullable=False, default="Lụa tơ tằm")
    kich_co = db.Column(db.Unicode(20), nullable=False, default="M")
    mau_sac = db.Column(db.Unicode(50), nullable=False, default="Đỏ đô")
    mau_hex = db.Column(db.String(20), nullable=False, default="#8b1e24")
    image_url = db.Column(db.Text, nullable=True)
    gia_ban = db.Column(db.Float, nullable=False)
    gia_nhap = db.Column(db.Numeric(18, 2), nullable=False, default=0)
    so_luong_ton = db.Column(db.Integer, nullable=False, default=0)
    nguong_toi_thieu = db.Column(db.Integer, nullable=False, default=5)
    trang_thai = db.Column(db.Unicode(30), nullable=False, default="Đang kinh doanh")
    mo_ta = db.Column(db.UnicodeText, nullable=True)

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
            "mau_hex": self.mau_hex or "#8b1e24",
            "image_url": self.image_url or "",
            "gia_ban": self.gia_ban,
            "gia_nhap": float(self.gia_nhap or 0),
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
    __tablename__ = "app_khach_hang"

    id = db.Column(db.Integer, primary_key=True)
    ma_kh = db.Column(db.String(30), unique=True, nullable=False, index=True)
    ho_ten = db.Column(db.Unicode(120), nullable=False)
    so_dien_thoai = db.Column(db.String(20), nullable=True, index=True)
    email = db.Column(db.String(120), nullable=True)
    dia_chi = db.Column(db.Unicode(255), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utc_now_naive)

    def to_dict(self):
        valid_orders = [
            order for order in self.don_hangs
            if order.trang_thai != "Đã hủy"
        ]

        tong_chi_tieu = sum(
            order.thanh_toan for order in valid_orders
        )

        hang_khach_hang = (
            "VIP" if tong_chi_tieu >= 10_000_000 else "Thường"
        )

        return {
            "id": self.id,
            "ma_kh": self.ma_kh,
            "ho_ten": self.ho_ten,
            "so_dien_thoai": self.so_dien_thoai or "",
            "email": self.email or "",
            "dia_chi": self.dia_chi or "",
            "so_don_hang": len(self.don_hangs),
            "tong_chi_tieu": tong_chi_tieu,
            "hang_khach_hang": hang_khach_hang,
        }


class Order(db.Model):
    __tablename__ = "app_don_hang"

    id = db.Column(db.Integer, primary_key=True)
    ma_don_hang = db.Column(db.String(30), unique=True, nullable=False, index=True)
    khach_hang_id = db.Column(db.Integer, db.ForeignKey("app_khach_hang.id"), nullable=False)
    tong_tien = db.Column(db.Float, nullable=False, default=0.0)
    giam_gia = db.Column(db.Float, nullable=False, default=0.0)
    ma_giam_gia = db.Column(db.String(30), nullable=True)
    phi_ship = db.Column(db.Float, nullable=False, default=0.0)
    vat_rate = db.Column(db.Float, nullable=False, default=0.0)
    thue_vat = db.Column(db.Float, nullable=False, default=0.0)
    thanh_toan = db.Column(db.Float, nullable=False, default=0.0)
    phuong_thuc_tt = db.Column(
        db.Unicode(60), nullable=False, default="Thanh toán khi nhận hàng (COD)"
    )
    kenh_ban = db.Column(db.Unicode(30), nullable=False, default="Online")
    dia_chi_giao = db.Column(db.Unicode(255), nullable=False)
    so_dien_thoai_nhan = db.Column(db.String(20), nullable=False, index=True)
    trang_thai = db.Column(db.Unicode(40), nullable=False, default="Chờ xác nhận")
    goi_qua = db.Column(db.Boolean, nullable=False, default=False)
    loi_chuc_thiep = db.Column(db.UnicodeText, nullable=True)
    ghi_chu = db.Column(db.UnicodeText, nullable=True)
    ngay_dat = db.Column(db.DateTime, nullable=False, default=utc_now_naive)

    khach_hang = db.relationship("Customer", backref="don_hangs")
    items = db.relationship(
        "OrderItem",
        backref="don_hang",
        cascade="all, delete-orphan",
        lazy="select",
    )

    def to_dict(self):
        item_list = [item.to_dict() for item in self.items]
        total_qty = sum(item.so_luong for item in self.items)
        summary = ", ".join(f"{item.ten_sp} (x{item.so_luong})" for item in self.items)
        return {
            "id": self.id,
            "ma_don_hang": self.ma_don_hang,
            "khach_hang_id": self.khach_hang_id,
            "ten_khach_hang": self.khach_hang.ho_ten if self.khach_hang else "",
            "items": item_list,
            "tom_tat_sp": summary,
            "tong_so_luong": total_qty,
            "tong_tien": self.tong_tien,
            "giam_gia": self.giam_gia,
            "ma_giam_gia": self.ma_giam_gia or "",
            "phi_ship": float(self.phi_ship or 0.0),
            "vat_rate": float(self.vat_rate or 0.0),
            "thue_vat": float(self.thue_vat or 0.0),
            "thanh_toan": self.thanh_toan,
            "phuong_thuc_tt": self.phuong_thuc_tt,
            "kenh_ban": self.kenh_ban,
            "dia_chi_giao": self.dia_chi_giao,
            "so_dien_thoai_nhan": self.so_dien_thoai_nhan,
            "trang_thai": self.trang_thai,
            "lich_su_trang_thai": [
                history.to_dict()
                for history in sorted(
                    self.lich_su_trang_thai,
                    key=lambda x: x.thoi_gian
                )
            ],
            "goi_qua": bool(self.goi_qua),
            "loi_chuc_thiep": self.loi_chuc_thiep or "",
            "ghi_chu": self.ghi_chu or "",
            "ngay_dat": self.ngay_dat.strftime("%Y-%m-%d %H:%M"),
        }


class OrderItem(db.Model):
    __tablename__ = "app_chi_tiet_don_hang"

    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("app_don_hang.id"), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey("san_pham_ao_dai.id"), nullable=False)
    ma_sp = db.Column(db.String(30), nullable=False)
    ten_sp = db.Column(db.Unicode(150), nullable=False)
    kich_co = db.Column(db.Unicode(20), nullable=False, default="M")
    mau_sac = db.Column(db.Unicode(50), nullable=False, default="")
    so_luong = db.Column(db.Integer, nullable=False, default=1)
    don_gia = db.Column(db.Float, nullable=False)
    thanh_tien = db.Column(db.Float, nullable=False)

    san_pham = db.relationship("AoDaiProduct", backref="order_items")

    def to_dict(self):
        return {
            "id": self.id,
            "product_id": self.product_id,
            "ma_sp": self.ma_sp,
            "ten_sp": self.ten_sp,
            "kich_co": self.kich_co,
            "mau_sac": self.mau_sac,
            "so_luong": self.so_luong,
            "don_gia": self.don_gia,
            "thanh_tien": self.thanh_tien,
        }


class StockReceipt(db.Model):
    __tablename__ = "app_phieu_nhap"

    id = db.Column(db.Integer, primary_key=True)
    ma_phieu = db.Column(db.String(30), unique=True, nullable=False, index=True)
    nha_cung_cap = db.Column(db.Unicode(150), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey("san_pham_ao_dai.id"), nullable=False)
    so_luong_nhap = db.Column(db.Integer, nullable=False)
    don_gia_nhap = db.Column(db.Float, nullable=False)
    tong_tien = db.Column(db.Float, nullable=False)
    ghi_chu = db.Column(db.UnicodeText, nullable=True)
    ngay_nhap = db.Column(db.DateTime, nullable=False, default=utc_now_naive)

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


class Voucher(db.Model):
    __tablename__ = "ma_giam_gia"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(40), unique=True, nullable=False, index=True)
    discount_type = db.Column(db.String(20), nullable=False, default="fixed")
    value = db.Column(db.Float, nullable=False)
    max_discount = db.Column(db.Float, nullable=True)
    min_order = db.Column(db.Float, nullable=False, default=0.0)
    label = db.Column(db.Unicode(255), nullable=False, default="")
    usage_limit = db.Column(db.Integer, nullable=True)
    used_count = db.Column(db.Integer, nullable=False, default=0)
    expires_at = db.Column(db.DateTime, nullable=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(
        db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None)
    )

    @property
    def is_expired(self) -> bool:
        return bool(self.expires_at and datetime.now(timezone.utc).replace(tzinfo=None) > self.expires_at)

    @property
    def is_exhausted(self) -> bool:
        return bool(self.usage_limit is not None and self.used_count >= self.usage_limit)

    @property
    def remaining_uses(self):
        if self.usage_limit is None:
            return None
        return max(0, self.usage_limit - self.used_count)

    @property
    def usage_percent(self) -> float:
        if self.usage_limit is None or self.usage_limit <= 0:
            return 0.0
        return round(min(100.0, (int(self.used_count or 0) / self.usage_limit) * 100.0), 1)

    @property
    def is_almost_exhausted(self) -> bool:
        if not self.is_available or self.usage_limit is None or self.usage_limit <= 0:
            return False
        rem = self.remaining_uses
        return rem is not None and (rem <= 5 or self.usage_percent >= 80.0)

    @property
    def status_code(self) -> str:
        if not self.is_active:
            return "inactive"
        if self.is_expired:
            return "expired"
        if self.is_exhausted:
            return "exhausted"
        if self.is_almost_exhausted:
            return "almost_exhausted"
        return "active"

    @property
    def status_label(self) -> str:
        mapping = {
            "active": "Còn hiệu lực",
            "almost_exhausted": "Sắp hết lượt",
            "exhausted": "Hết lượt",
            "expired": "Hết hạn",
            "inactive": "Tạm ngưng",
        }
        return mapping.get(self.status_code, "Còn hiệu lực")

    @property
    def is_available(self) -> bool:
        return bool(self.is_active and not self.is_expired and not self.is_exhausted)

    def to_dict(self):
        return {
            "id": self.id,
            "code": self.code,
            "discount_type": self.discount_type,
            "value": float(self.value or 0.0),
            "max_discount": float(self.max_discount) if self.max_discount is not None else None,
            "min_order": float(self.min_order or 0.0),
            "label": self.label or "",
            "usage_limit": self.usage_limit,
            "used_count": int(self.used_count or 0),
            "usage_count": int(self.used_count or 0),
            "usage_percent": self.usage_percent,
            "remaining_uses": self.remaining_uses,
            "expires_at": self.expires_at.strftime("%Y-%m-%d %H:%M") if self.expires_at else "",
            "expires_date": self.expires_at.strftime("%Y-%m-%d") if self.expires_at else "",
            "is_active": bool(self.is_active),
            "is_expired": self.is_expired,
            "is_exhausted": self.is_exhausted,
            "is_almost_exhausted": self.is_almost_exhausted,
            "is_available": self.is_available,
            "status_code": self.status_code,
            "status_label": self.status_label,
            "created_at": self.created_at.strftime("%Y-%m-%d %H:%M") if self.created_at else "",
        }

class StockLog(db.Model):
    __tablename__ = "stock_log"

    id = db.Column(db.Integer, primary_key=True)

    product_id = db.Column(
        db.Integer,
        db.ForeignKey("san_pham_ao_dai.id"),
        nullable=True
    )

    ma_sp = db.Column(db.String(30), nullable=False)
    ten_sp = db.Column(db.Unicode(150), nullable=False)

    kich_co = db.Column(db.Unicode(20), nullable=True)
    mau_sac = db.Column(db.Unicode(50), nullable=True)

    loai_bien_dong = db.Column(db.String(30), nullable=False)

    so_luong_thay_doi = db.Column(db.Integer, nullable=False)

    ton_truoc = db.Column(db.Integer, nullable=False)
    ton_sau = db.Column(db.Integer, nullable=False)

    ma_tham_chieu = db.Column(db.String(50), nullable=True)

    ghi_chu = db.Column(db.Unicode(500), nullable=True)

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=True
    )

    thoi_gian = db.Column(
        db.DateTime,
        nullable=False,
        default=utc_now_naive,
        index=True
    )

    san_pham = db.relationship("AoDaiProduct")
    nguoi_thuc_hien = db.relationship("User")

    def to_dict(self):
        return {
            "id": self.id,
            "product_id": self.product_id,
            "ma_sp": self.ma_sp,
            "ten_sp": self.ten_sp,
            "kich_co": self.kich_co or "",
            "mau_sac": self.mau_sac or "",
            "loai_bien_dong": self.loai_bien_dong,
            "so_luong_thay_doi": self.so_luong_thay_doi,
            "ton_truoc": self.ton_truoc,
            "ton_sau": self.ton_sau,
            "ma_tham_chieu": self.ma_tham_chieu or "",
            "ghi_chu": self.ghi_chu or "",
            "nguoi_thuc_hien": (
                self.nguoi_thuc_hien.full_name
                if self.nguoi_thuc_hien else "Khách hàng online"
            ),
            "thoi_gian": (
                self.thoi_gian.strftime("%d/%m/%Y %H:%M:%S")
                if self.thoi_gian else ""
            )
        }


class ProductReview(db.Model):
    __tablename__ = "danh_gia_san_pham"

    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(
        db.Integer, db.ForeignKey("san_pham_ao_dai.id"), nullable=False, index=True
    )
    ten_khach = db.Column(db.Unicode(100), nullable=False)
    so_sao = db.Column(db.Integer, nullable=False)
    binh_luan = db.Column(db.Unicode(500), nullable=True)
    ngay_tao = db.Column(db.DateTime, nullable=False, default=utc_now_naive)

    san_pham = db.relationship("AoDaiProduct", backref="reviews")

    def to_dict(self):
        return {
            "id": self.id,
            "product_id": self.product_id,
            "ten_khach": self.ten_khach,
            "so_sao": int(self.so_sao),
            "binh_luan": self.binh_luan or "",
            "ngay_tao": self.ngay_tao.strftime("%d/%m/%Y %H:%M") if self.ngay_tao else "",
        }
<<<<<<< HEAD
=======

class OrderStatusHistory(db.Model):
    __tablename__ = "order_status_history"

    id = db.Column(db.Integer, primary_key=True)

    order_id = db.Column(
        db.Integer,
        db.ForeignKey("app_don_hang.id"),
        nullable=False,
        index=True
    )

    trang_thai_cu = db.Column(db.Unicode(40), nullable=True)
    trang_thai_moi = db.Column(db.Unicode(40), nullable=False)

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=True
    )

    nguoi_thuc_hien = db.Column(db.Unicode(100), nullable=True)
    vai_tro = db.Column(db.String(20), nullable=True)
    ghi_chu = db.Column(db.UnicodeText, nullable=True)

    thoi_gian = db.Column(
        db.DateTime,
        nullable=False,
        default=datetime.utcnow,
        index=True
    )

    don_hang = db.relationship("Order", backref="lich_su_trang_thai")
    user = db.relationship("User")

    def to_dict(self):
        return {
            "id": self.id,
            "order_id": self.order_id,
            "ma_don_hang": self.don_hang.ma_don_hang if self.don_hang else "",
            "trang_thai_cu": self.trang_thai_cu or "",
            "trang_thai_moi": self.trang_thai_moi,
            "user_id": self.user_id,
            "nguoi_thuc_hien": self.nguoi_thuc_hien or "Khách hàng",
            "vai_tro": self.vai_tro or "customer",
            "ghi_chu": self.ghi_chu or "",
            "thoi_gian": (
                self.thoi_gian.strftime("%d/%m/%Y %H:%M:%S")
                if self.thoi_gian else ""
            )
        }


class RevenueSummary(db.Model):
    """Lưu trữ vĩnh viễn bảng tổng hợp doanh thu theo ngày (YYYY-MM-DD) và theo tháng (YYYY-MM)."""

    __tablename__ = "tong_hop_doanh_thu"
    __table_args__ = (
        db.UniqueConstraint("period_type", "period_key", name="uq_revenue_period"),
    )

    id = db.Column(db.Integer, primary_key=True)
    period_type = db.Column(db.String(10), nullable=False, index=True)  # "day" | "month"
    period_key = db.Column(db.String(20), nullable=False, index=True)  # "YYYY-MM-DD" | "YYYY-MM"
    order_count = db.Column(db.Integer, nullable=False, default=0)
    completed_order_count = db.Column(db.Integer, nullable=False, default=0)
    online_order_count = db.Column(db.Integer, nullable=False, default=0)
    pos_order_count = db.Column(db.Integer, nullable=False, default=0)
    total_revenue = db.Column(db.Float, nullable=False, default=0.0)
    completed_revenue = db.Column(db.Float, nullable=False, default=0.0)
    online_revenue = db.Column(db.Float, nullable=False, default=0.0)
    pos_revenue = db.Column(db.Float, nullable=False, default=0.0)
    total_discount = db.Column(db.Float, nullable=False, default=0.0)
    updated_at = db.Column(
        db.DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
    )

    def _display_label(self) -> str:
        try:
            if self.period_type == "day":
                return datetime.strptime(self.period_key, "%Y-%m-%d").strftime("%d/%m/%Y")
            if self.period_type == "month":
                return datetime.strptime(self.period_key, "%Y-%m").strftime("Tháng %m/%Y")
        except ValueError:
            pass
        return self.period_key

    def to_dict(self):
        return {
            "id": self.id,
            "period_type": self.period_type,
            "period": self.period_key,
            "label": self._display_label(),
            "order_count": int(self.order_count or 0),
            "completed_order_count": int(self.completed_order_count or 0),
            "online_order_count": int(self.online_order_count or 0),
            "pos_order_count": int(self.pos_order_count or 0),
            "revenue": round(float(self.total_revenue or 0.0), 2),
            "total_revenue": round(float(self.total_revenue or 0.0), 2),
            "completed_revenue": round(float(self.completed_revenue or 0.0), 2),
            "online_revenue": round(float(self.online_revenue or 0.0), 2),
            "pos_revenue": round(float(self.pos_revenue or 0.0), 2),
            "total_discount": round(float(self.total_discount or 0.0), 2),
            "updated_at": self.updated_at.strftime("%Y-%m-%d %H:%M") if self.updated_at else "",
        }
class Appointment(db.Model):
    """Lịch hẹn đo và thử áo dài của khách hàng (SQLite / PostgreSQL / SQL Server)."""

    __tablename__ = "app_lich_hen"

    id = db.Column(db.Integer, primary_key=True)
    ma_lich_hen = db.Column(db.String(40), unique=True, nullable=False, index=True)
    ma_kh = db.Column(db.String(30), nullable=False, index=True)
    ngay_thu_do = db.Column(db.Date, nullable=False, index=True)
    ngay_hen_giao_ao = db.Column(db.Date, nullable=True)
    trang_thai = db.Column(db.Unicode(40), nullable=False, default="Đã đặt")
    ghi_chu = db.Column(db.Unicode(500), nullable=True)
    created_at = db.Column(
        db.DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
    )


BANNER_THEMES = ("theme-tet", "theme-wedding", "theme-heritage")


class HeroBanner(db.Model):
    """Lưu trữ các cảnh (slide) và hình ảnh Hero Banner trên trang chủ."""

    __tablename__ = "banner_slides"

    id = db.Column(db.Integer, primary_key=True)
    badge = db.Column(db.Unicode(100), nullable=False, default="🌸 Bộ Sưu Tập Mới")
    title = db.Column(db.Unicode(180), nullable=False)
    description = db.Column(db.Unicode(500), nullable=False, default="")
    cta_label = db.Column(db.Unicode(80), nullable=False, default="Khám phá ngay →")
    cta_category = db.Column(db.Unicode(80), nullable=False, default="")
    theme = db.Column(db.String(30), nullable=False, default="theme-tet")
    image_url = db.Column(db.Text, nullable=True)
    sort_order = db.Column(db.Integer, nullable=False, default=1)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(
        db.DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
    )

    def to_dict(self):
        return {
            "id": self.id,
            "badge": self.badge,
            "title": self.title,
            "description": self.description,
            "cta_label": self.cta_label,
            "cta_category": self.cta_category or "",
            "theme": self.theme if self.theme in BANNER_THEMES else "theme-tet",
            "image_url": self.image_url or "",
            "sort_order": int(self.sort_order or 1),
            "is_active": bool(self.is_active),
        }
>>>>>>> origin/main
