import re
from datetime import datetime, timezone
from functools import wraps
from urllib.parse import quote_plus

from flask import Blueprint, jsonify, request
from flask_login import current_user, login_required

from models import (
    PAYMENT_METHODS,
    AoDaiProduct,
    Customer,
    Order,
    OrderItem,
    Voucher,
    db,
)

from stock_log_service import ghi_nhan_bien_dong_kho
from revenue_service import sync_revenue_summaries

store_bp = Blueprint("store_cart", __name__)

SHIPPING_FEE = 30000.0
FREE_SHIPPING_THRESHOLD = 1500000.0
DEFAULT_VAT_RATE = 8.0
FREE_GIFT_QTY_THRESHOLD = 5
AVAILABLE_CART_SIZES = ["S", "M", "L", "XL"]

BANK_TRANSFER_INFO = {
    "bank_id": "VCB",
    "bank_name": "Vietcombank",
    "account_no": "1028688999",
    "account_name": "TIEM AO DAI DI SAN",
    "branch": "Chi nhánh Huế",
}

DEFAULT_VOUCHERS = [
    {
        "code": "AODAI10",
        "discount_type": "percent",
        "value": 10.0,
        "max_discount": 500000.0,
        "min_order": 500000.0,
        "label": "Giảm 10% (tối đa 500.000đ) cho đơn từ 500.000đ",
        "usage_limit": 200,
        "is_active": True,
    },
    {
        "code": "TET2026",
        "discount_type": "fixed",
        "value": 100000.0,
        "max_discount": None,
        "min_order": 1000000.0,
        "label": "Giảm 100.000đ cho đơn từ 1.000.000đ",
        "usage_limit": 100,
        "is_active": True,
    },
    {
        "code": "CHAOBAO",
        "discount_type": "fixed",
        "value": 50000.0,
        "max_discount": None,
        "min_order": 0.0,
        "label": "Giảm 50.000đ chào khách hàng mới",
        "usage_limit": None,
        "is_active": True,
    },
]

VN_PHONE_REGEX = re.compile(r"^0(?:3|5|7|8|9)\d{8}$")
EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


# =========================================================
# SAFE PARSING & VALIDATION HELPERS
# =========================================================

def _json_body() -> dict:
    raw = request.get_json(silent=True)
    return raw if isinstance(raw, dict) else {}


def _safe_str(val) -> str:
    if val is None or isinstance(val, (dict, list)):
        return ""
    return str(val).strip()


def _parse_int(val, default=None):
    try:
        if val is None or isinstance(val, bool) or isinstance(val, (dict, list)):
            return default
        if isinstance(val, str) and not val.strip():
            return default
        return int(val)
    except (TypeError, ValueError):
        return default


def _parse_float(val, default=None):
    try:
        if val is None or isinstance(val, bool) or isinstance(val, (dict, list)):
            return default
        if isinstance(val, str) and not val.strip():
            return default
        num = float(val)
        if num != num or num in (float("inf"), float("-inf")):
            return default
        return num
    except (TypeError, ValueError):
        return default


def _parse_expiry_datetime(raw):
    text = _safe_str(raw)
    if not text:
        return None, None
    for fmt, end_of_day in (
        ("%Y-%m-%d", True),
        ("%Y-%m-%d %H:%M", False),
        ("%Y-%m-%dT%H:%M", False),
        ("%Y-%m-%d %H:%M:%S", False),
        ("%Y-%m-%dT%H:%M:%S", False),
    ):
        try:
            dt = datetime.strptime(text, fmt)
            if end_of_day:
                dt = dt.replace(hour=23, minute=59, second=59)
            return dt, None
        except ValueError:
            continue
    return None, "Định dạng ngày hết hạn không hợp lệ (dùng YYYY-MM-DD hoặc YYYY-MM-DD HH:MM)."


def normalize_vn_phone(raw) -> str:
    cleaned = re.sub(r"[\s.\-()]+", "", _safe_str(raw))
    if cleaned.startswith("+84") and len(cleaned) == 12:
        cleaned = "0" + cleaned[3:]
    elif cleaned.startswith("84") and len(cleaned) == 11:
        cleaned = "0" + cleaned[2:]
    return cleaned


def is_valid_vn_phone(phone: str) -> bool:
    return bool(VN_PHONE_REGEX.fullmatch(phone or ""))


def is_valid_email(email: str) -> bool:
    if not email:
        return True
    return bool(EMAIL_REGEX.fullmatch(email))


def calculate_shipping_fee(subtotal: float) -> float:
    if subtotal <= 0 or subtotal >= FREE_SHIPPING_THRESHOLD:
        return 0.0
    return SHIPPING_FEE


MAX_VAT_RATE = 20.0


def sanitize_vat_rate(raw_rate, default: float = 0.0) -> float:
    """Chuẩn hóa thuế suất VAT về khoảng an toàn [0, 20]%."""
    parsed = _parse_float(raw_rate, default)
    if parsed is None or parsed <= 0:
        return 0.0
    return min(MAX_VAT_RATE, round(float(parsed), 2))


def calculate_free_ship_progress(subtotal: float) -> dict:
    """Tính số tiền cần mua thêm và phần trăm tiến độ miễn phí vận chuyển."""
    safe_subtotal = _parse_float(subtotal, 0.0) or 0.0
    safe_subtotal = max(0.0, safe_subtotal)
    remaining = max(0.0, FREE_SHIPPING_THRESHOLD - safe_subtotal)
    progress = min(100, int(round((safe_subtotal / FREE_SHIPPING_THRESHOLD) * 100))) if FREE_SHIPPING_THRESHOLD > 0 else 100
    return {
        "free_ship_remaining": remaining,
        "free_ship_progress_percent": progress,
    }


def calculate_vat_amount(taxable_amount: float, vat_rate: float = DEFAULT_VAT_RATE) -> float:
    safe_amount = _parse_float(taxable_amount, 0.0) or 0.0
    safe_rate = sanitize_vat_rate(vat_rate, 0.0)
    if safe_amount <= 0 or safe_rate <= 0:
        return 0.0
    return round(float(safe_amount) * (safe_rate / 100.0), 0)


def build_vietqr_url(amount: float, add_info: str) -> str:
    amt = max(0, int(round(amount or 0)))
    bank_id = BANK_TRANSFER_INFO["bank_id"]
    account_no = BANK_TRANSFER_INFO["account_no"]
    account_name = BANK_TRANSFER_INFO["account_name"]
    return (
        f"https://img.vietqr.io/image/{bank_id}-{account_no}-compact2.png"
        f"?amount={amt}&addInfo={quote_plus(add_info)}&accountName={quote_plus(account_name)}"
    )


def build_bank_transfer_payload(amount: float, order_code: str = "") -> dict:
    content = f"TT {order_code}".strip() if order_code else "TT DON HANG AO DAI"
    return {
        **BANK_TRANSFER_INFO,
        "amount": float(max(0.0, round(amount or 0.0, 0))),
        "transfer_content": content,
        "qr_url": build_vietqr_url(amount, content),
    }


def _generate_code(prefix: str, model, column_name: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%y%m%d")
    base_count = model.query.count() + 1
    while True:
        candidate = f"{prefix}{stamp}{base_count:03d}"
        exists = model.query.filter(getattr(model, column_name) == candidate).first()
        if not exists:
            return candidate
        base_count += 1


def _permission_required(permission: str):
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
# VOUCHER DB SERVICES
# =========================================================

def seed_default_vouchers():
    if Voucher.query.first():
        return
    for item in DEFAULT_VOUCHERS:
        db.session.add(Voucher(**item))


def get_active_vouchers() -> list[Voucher]:
    rows = Voucher.query.filter_by(is_active=True).order_by(Voucher.id.asc()).all()
    return [v for v in rows if v.is_available]


def calculate_voucher_discount(code: str, subtotal: float):
    """Tính giảm giá từ bảng Voucher trong DB (kiểm tra trạng thái, hạn dùng, lượt dùng, đơn tối thiểu)."""
    clean = _safe_str(code).upper()
    if not clean:
        return 0.0, "", None, None

    voucher = Voucher.query.filter_by(code=clean).first()
    if not voucher:
        return 0.0, "", f"Mã giảm giá '{clean}' không tồn tại.", None
    if not voucher.is_active:
        return 0.0, "", f"Mã giảm giá '{clean}' hiện đang tạm ngưng.", None
    if voucher.is_expired:
        return 0.0, "", f"Mã giảm giá '{clean}' đã hết hạn sử dụng.", None
    if voucher.is_exhausted:
        return 0.0, "", f"Mã giảm giá '{clean}' đã hết lượt sử dụng.", None

    min_order = float(voucher.min_order or 0.0)
    if subtotal < min_order:
        min_v = int(min_order)
        return (
            0.0,
            "",
            f"Mã '{clean}' áp dụng cho đơn từ {min_v:,}đ.".replace(",", "."),
            None,
        )

    if voucher.discount_type == "percent":
        discount = subtotal * (float(voucher.value) / 100.0)
        if voucher.max_discount is not None and voucher.max_discount > 0:
            discount = min(discount, float(voucher.max_discount))
    else:
        discount = float(voucher.value)

    discount = min(max(0.0, discount), max(0.0, subtotal))
    return round(discount, 0), clean, None, voucher


def _format_voucher_label(discount_type: str, value: float, max_discount, min_order: float) -> str:
    if discount_type == "percent":
        base = f"Giảm {int(value) if float(value).is_integer() else value}%"
        if max_discount:
            base += f" (tối đa {int(max_discount):,}đ)".replace(",", ".")
    else:
        base = f"Giảm {int(value):,}đ".replace(",", ".")
    if min_order and min_order > 0:
        base += f" cho đơn từ {int(min_order):,}đ".replace(",", ".")
    return base


# =========================================================
# PUBLIC CART, VOUCHER & CHECKOUT APIs
# =========================================================

@store_bp.get("/api/store/vouchers")
def api_store_active_vouchers():
    vouchers = get_active_vouchers()
    return jsonify(
        {
            "success": True,
            "vouchers": [v.to_dict() for v in vouchers],
            "shipping_fee": SHIPPING_FEE,
            "free_shipping_threshold": FREE_SHIPPING_THRESHOLD,
            "vat_rate": DEFAULT_VAT_RATE,
            "free_gift_qty_threshold": FREE_GIFT_QTY_THRESHOLD,
            "bank_info": BANK_TRANSFER_INFO,
        }
    )


@store_bp.post("/api/store/voucher")
def api_check_voucher():
    data = _json_body()
    code = _safe_str(data.get("code"))
    subtotal = _parse_float(data.get("subtotal"), None)
    if subtotal is None or subtotal < 0:
        return jsonify({"success": False, "message": "Tổng tiền không hợp lệ."}), 400

    discount, applied_code, err, _ = calculate_voucher_discount(code, subtotal)
    if err:
        return jsonify({"success": False, "message": err}), 400

    shipping_fee = calculate_shipping_fee(subtotal)
    subtotal_after_discount = max(0.0, subtotal - discount)
    final_total = subtotal_after_discount + shipping_fee
    return jsonify(
        {
            "success": True,
            "code": applied_code,
            "discount": discount,
            "shipping_fee": shipping_fee,
            "free_shipping_threshold": FREE_SHIPPING_THRESHOLD,
            "subtotal_after_discount": subtotal_after_discount,
            "final_total": final_total,
            "message": f"Áp dụng mã {applied_code} thành công (-{int(discount):,}đ).".replace(
                ",", "."
            ),
        }
    )


@store_bp.post("/api/store/cart/sync")
def api_sync_cart():
    """Đồng bộ lại giá bán, ảnh thumbnail, size, trạng thái kinh doanh & tồn kho mới nhất khi khách mở giỏ hàng."""
    data = _json_body()
    raw_items = data.get("items")
    if not isinstance(raw_items, list):
        return jsonify({"success": False, "message": "Danh sách giỏ hàng không hợp lệ."}), 400

    synced_items = []
    warnings = []
    seen_variants = {}
    ordered_keys = []
    allowed_sizes = {"S", "M", "L", "XL", "XXL", "FREE", "MAY ĐO"}

    for entry in raw_items:
        if not isinstance(entry, dict):
            continue
        pid = _parse_int(entry.get("product_id"))
        qty = _parse_int(entry.get("so_luong"), 1)
        old_price = _parse_float(entry.get("gia_ban"), None)
        raw_size = _safe_str(entry.get("kich_co")).upper()
        chosen_size = raw_size if raw_size in allowed_sizes else ""
        if pid is None or qty is None or qty <= 0:
            continue
        key = (pid, chosen_size)
        if key in seen_variants:
            seen_variants[key]["qty"] += qty
        else:
            seen_variants[key] = {"qty": qty, "old_price": old_price}
            ordered_keys.append(key)

    subtotal = 0.0
    total_qty = 0
    allocated_by_product = {}
    warned_missing_pids = set()
    warned_discontinued_pids = set()
    warned_price_pids = set()

    for pid, chosen_size in ordered_keys:
        meta = seen_variants[(pid, chosen_size)]
        requested_qty = meta["qty"]
        old_price = meta["old_price"]
        prod = db.session.get(AoDaiProduct, pid)

        if not prod:
            if pid not in warned_missing_pids:
                warned_missing_pids.add(pid)
                warnings.append(f"Một sản phẩm (ID #{pid}) không còn tồn tại và đã được gỡ khỏi giỏ.")
            continue

        final_size = chosen_size or prod.kich_co
        if prod.trang_thai != "Đang kinh doanh":
            if pid not in warned_discontinued_pids:
                warned_discontinued_pids.add(pid)
                warnings.append(f"'{prod.ten_sp}' đã ngừng kinh doanh — vui lòng xóa khỏi giỏ hàng.")
            synced_items.append(
                {
                    "product_id": prod.id,
                    "ma_sp": prod.ma_sp,
                    "ten_sp": prod.ten_sp,
                    "kich_co": final_size,
                    "mau_sac": prod.mau_sac,
                    "mau_hex": prod.mau_hex or "#8b1e24",
                    "image_url": prod.image_url or "",
                    "available_sizes": AVAILABLE_CART_SIZES,
                    "gia_ban": prod.gia_ban,
                    "so_luong": requested_qty,
                    "max_stock": 0,
                    "out_of_stock": True,
                    "unavailable": True,
                    "price_changed": False,
                    "stock_adjusted": False,
                    "warning": "Sản phẩm đã ngừng kinh doanh",
                }
            )
            continue

        price_changed = old_price is not None and abs(float(prod.gia_ban) - float(old_price)) >= 1
        if price_changed and pid not in warned_price_pids:
            warned_price_pids.add(pid)
            warnings.append(
                f"Giá '{prod.ten_sp}' vừa cập nhật từ {int(old_price):,}đ sang {int(prod.gia_ban):,}đ.".replace(
                    ",", "."
                )
            )

        already_used = allocated_by_product.get(pid, 0)
        remaining_for_variant = max(0, int(prod.so_luong_ton or 0) - already_used)
        out_of_stock = prod.so_luong_ton <= 0 or remaining_for_variant <= 0
        stock_adjusted = False
        final_qty = requested_qty
        item_warning = ""

        if out_of_stock:
            item_warning = "Sản phẩm vừa hết hàng"
            warnings.append(f"'{prod.ten_sp}' vừa hết hàng trong kho.")
        elif requested_qty > remaining_for_variant:
            stock_adjusted = True
            final_qty = remaining_for_variant
            item_warning = f"Chỉ còn {remaining_for_variant} sản phẩm (đã điều chỉnh từ {requested_qty})"
            warnings.append(
                f"'{prod.ten_sp}' chỉ còn {prod.so_luong_ton} sản phẩm, giỏ hàng đã tự điều chỉnh."
            )

        if not out_of_stock:
            allocated_by_product[pid] = already_used + final_qty
            subtotal += prod.gia_ban * final_qty
            total_qty += final_qty

        synced_items.append(
            {
                "product_id": prod.id,
                "ma_sp": prod.ma_sp,
                "ten_sp": prod.ten_sp,
                "kich_co": final_size,
                "mau_sac": prod.mau_sac,
                "mau_hex": prod.mau_hex or "#8b1e24",
                "image_url": prod.image_url or "",
                "available_sizes": AVAILABLE_CART_SIZES,
                "gia_ban": prod.gia_ban,
                "so_luong": final_qty,
                "max_stock": prod.so_luong_ton,
                "out_of_stock": out_of_stock,
                "unavailable": False,
                "price_changed": price_changed,
                "old_price": old_price if price_changed else None,
                "stock_adjusted": stock_adjusted,
                "warning": item_warning,
            }
        )

    shipping_fee = calculate_shipping_fee(subtotal)
    free_ship_meta = calculate_free_ship_progress(subtotal)
    vat_amount = calculate_vat_amount(subtotal, DEFAULT_VAT_RATE)
    gift_box_remaining_qty = max(0, FREE_GIFT_QTY_THRESHOLD - total_qty)
    return jsonify(
        {
            "success": True,
            "items": synced_items,
            "warnings": warnings,
            "has_changes": len(warnings) > 0,
            "total_qty": total_qty,
            "subtotal": subtotal,
            "shipping_fee": shipping_fee,
            "free_shipping_threshold": FREE_SHIPPING_THRESHOLD,
            "free_ship_remaining": free_ship_meta["free_ship_remaining"],
            "free_ship_progress_percent": free_ship_meta["free_ship_progress_percent"],
            "vat_rate": DEFAULT_VAT_RATE,
            "vat_amount": vat_amount,
            "free_gift_qty_threshold": FREE_GIFT_QTY_THRESHOLD,
            "gift_box_remaining_qty": gift_box_remaining_qty,
            "qualifies_free_gift": total_qty >= FREE_GIFT_QTY_THRESHOLD,
            "bank_info": BANK_TRANSFER_INFO,
        }
    )


@store_bp.post("/api/store/checkout")
def api_store_checkout():
    data = _json_body()
    ho_ten = _safe_str(data.get("ho_ten"))
    raw_phone = _safe_str(data.get("so_dien_thoai"))
    so_dien_thoai = normalize_vn_phone(raw_phone)
    email = _safe_str(data.get("email"))
    dia_chi_giao = _safe_str(data.get("dia_chi_giao"))
    phuong_thuc_tt = _safe_str(data.get("phuong_thuc_tt")) or PAYMENT_METHODS[0]
    ghi_chu = _safe_str(data.get("ghi_chu"))
    voucher_code = _safe_str(data.get("ma_giam_gia"))
    goi_qua_requested = bool(data.get("goi_qua"))
    loi_chuc_thiep = _safe_str(data.get("loi_chuc_thiep"))
    apply_vat = bool(data.get("apply_vat"))
    raw_vat_rate = data.get("vat_rate")
    vat_rate = 0.0
    if apply_vat or raw_vat_rate is not None:
        parsed_vat = _parse_float(raw_vat_rate, DEFAULT_VAT_RATE)
        if parsed_vat is None or parsed_vat < 0 or parsed_vat > 20:
            return jsonify({"success": False, "message": "Thuế suất VAT không hợp lệ (0% - 20%)."}), 400
        vat_rate = parsed_vat if apply_vat or parsed_vat > 0 else 0.0
    raw_items = data.get("items")

    if not ho_ten or not raw_phone or not dia_chi_giao:
        return jsonify(
            {
                "success": False,
                "message": "Vui lòng nhập đầy đủ họ tên, số điện thoại và địa chỉ giao hàng.",
            }
        ), 400

    if not is_valid_vn_phone(so_dien_thoai):
        return jsonify(
            {
                "success": False,
                "message": "Số điện thoại Việt Nam không hợp lệ (gồm 10 chữ số, bắt đầu bằng 03, 05, 07, 08 hoặc 09).",
            }
        ), 400

    if not is_valid_email(email):
        return jsonify(
            {
                "success": False,
                "message": "Địa chỉ email không đúng định dạng.",
            }
        ), 400

    if len(loi_chuc_thiep) > 300:
        return jsonify(
            {
                "success": False,
                "message": "Lời chúc trên thiệp không được vượt quá 300 ký tự.",
            }
        ), 400

    if not isinstance(raw_items, list) or len(raw_items) == 0:
        return jsonify({"success": False, "message": "Giỏ hàng đang trống."}), 400

    if phuong_thuc_tt not in PAYMENT_METHODS:
        phuong_thuc_tt = PAYMENT_METHODS[0]

    # Kiểm tra từng dòng sản phẩm (hỗ trợ mua nhiều size khác nhau của cùng 1 mẫu áo dài)
    allowed_sizes = {"S", "M", "L", "XL", "XXL", "FREE", "MAY ĐO"}
    merged_by_variant = {}
    total_by_product = {}
    for entry in raw_items:
        if not isinstance(entry, dict):
            return jsonify(
                {"success": False, "message": "Dữ liệu sản phẩm trong giỏ hàng không hợp lệ."}
            ), 400
        pid = _parse_int(entry.get("product_id"))
        qty = _parse_int(entry.get("so_luong"))
        raw_size = _safe_str(entry.get("kich_co")).upper()
        if pid is None or qty is None or qty <= 0:
            return jsonify(
                {"success": False, "message": "Sản phẩm hoặc số lượng trong giỏ không hợp lệ."}
            ), 400
        chosen_size = raw_size if raw_size in allowed_sizes else ""
        key = (pid, chosen_size)
        merged_by_variant[key] = merged_by_variant.get(key, 0) + qty
        total_by_product[pid] = total_by_product.get(pid, 0) + qty

    product_map = {}
    for pid, total_qty in total_by_product.items():
        prod = db.session.get(AoDaiProduct, pid)
        if not prod or prod.trang_thai != "Đang kinh doanh":
            return jsonify(
                {"success": False, "message": "Một sản phẩm trong giỏ không còn kinh doanh."}
            ), 404
        if prod.so_luong_ton < total_qty:
            return jsonify(
                {
                    "success": False,
                    "message": f"'{prod.ten_sp}' chỉ còn {prod.so_luong_ton} sản phẩm trong kho.",
                }
            ), 400
        product_map[pid] = prod

    order_items = []
    subtotal = 0.0
    for (pid, chosen_size), qty in merged_by_variant.items():
        prod = product_map[pid]
        final_size = chosen_size or prod.kich_co
        line_total = prod.gia_ban * qty
        subtotal += line_total
        order_items.append((prod, final_size, qty, line_total))

    total_aodai_qty = sum(qty for _, _, qty, _ in order_items)
    auto_gift_bonus = total_aodai_qty >= FREE_GIFT_QTY_THRESHOLD
    goi_qua = goi_qua_requested or auto_gift_bonus
    if not goi_qua:
        loi_chuc_thiep = ""

    discount, applied_code, voucher_err, voucher_obj = calculate_voucher_discount(
        voucher_code, subtotal
    )
    if voucher_err:
        return jsonify({"success": False, "message": voucher_err}), 400

    phi_ship = calculate_shipping_fee(subtotal)
    taxable_amount = max(0.0, subtotal - discount)
    thue_vat = calculate_vat_amount(taxable_amount, vat_rate) if vat_rate > 0 else 0.0
    thanh_toan = taxable_amount + phi_ship + thue_vat

    full_note = ghi_chu
    if goi_qua:
        prefix_gift = "Gói quà — Tặng kèm hộp quà & thiệp (đơn từ 5 áo dài)" if auto_gift_bonus else "Gói quà & thiệp"
        gift_tag = f"[{prefix_gift}: {loi_chuc_thiep}]" if loi_chuc_thiep else f"[{prefix_gift}]"
        full_note = f"{gift_tag} {ghi_chu}".strip() if ghi_chu else gift_tag

    try:
        customer = Customer.query.filter_by(so_dien_thoai=so_dien_thoai).first()
        if not customer:
            customer = Customer(
                ma_kh=_generate_code("KH", Customer, "ma_kh"),
                ho_ten=ho_ten,
                so_dien_thoai=so_dien_thoai,
                email=email,
                dia_chi=dia_chi_giao,
            )
            db.session.add(customer)
            db.session.flush()
        else:
            customer.ho_ten = ho_ten
            if email:
                customer.email = email
            customer.dia_chi = dia_chi_giao

        order = Order(
            ma_don_hang=_generate_code("DH", Order, "ma_don_hang"),
            khach_hang_id=customer.id,
            tong_tien=subtotal,
            giam_gia=discount,
            ma_giam_gia=applied_code or None,
            phi_ship=phi_ship,
            vat_rate=vat_rate,
            thue_vat=thue_vat,
            thanh_toan=thanh_toan,
            phuong_thuc_tt=phuong_thuc_tt,
            kenh_ban="Online",
            dia_chi_giao=dia_chi_giao,
            so_dien_thoai_nhan=so_dien_thoai,
            trang_thai="Chờ xác nhận",
            goi_qua=goi_qua,
            loi_chuc_thiep=loi_chuc_thiep or None,
            ghi_chu=full_note,
        )
        db.session.add(order)
        db.session.flush()

        
        for prod, final_size, qty, line_total in order_items:

            # Lưu tồn kho trước khi bán
            ton_truoc = prod.so_luong_ton

            # Trừ số lượng sản phẩm
            prod.so_luong_ton -= qty

            # Ghi lịch sử bán online
            ghi_nhan_bien_dong_kho(
                prod=prod,
                loai_bien_dong="BAN_ONLINE",
                so_luong_thay_doi=-qty,
                ton_truoc=ton_truoc,
                ma_tham_chieu=order.ma_don_hang,
                ghi_chu="Khách hàng đặt hàng trên website",
                user_id=None,
                kich_co=final_size
            )

            db.session.add(
                OrderItem(
                    order_id=order.id,
                    product_id=prod.id,
                    ma_sp=prod.ma_sp,
                    ten_sp=prod.ten_sp,
                    kich_co=final_size,
                    mau_sac=prod.mau_sac,
                    so_luong=qty,
                    don_gia=prod.gia_ban,
                    thanh_tien=line_total,
                )
            )


        if voucher_obj is not None:
            voucher_obj.used_count = int(voucher_obj.used_count or 0) + 1

        db.session.flush()
        sync_revenue_summaries(commit=False)
        db.session.commit()

        bank_transfer = build_bank_transfer_payload(order.thanh_toan, order.ma_don_hang)
        return jsonify(
            {
                "success": True,
                "message": f"Đặt hàng thành công! Mã đơn của bạn là {order.ma_don_hang}.",
                "order": order.to_dict(),
                "auto_gift_bonus": auto_gift_bonus,
                "bank_transfer": bank_transfer,
            }
        ), 201
    except Exception:
        db.session.rollback()
        return jsonify(
            {"success": False, "message": "Không thể tạo đơn hàng lúc này. Vui lòng thử lại."}
        ), 500


# =========================================================
# ADMIN VOUCHER MANAGEMENT APIs (TV2)
# =========================================================

@store_bp.get("/api/admin/vouchers")
@_permission_required("manage_products")
def api_admin_list_vouchers():
    rows = Voucher.query.order_by(Voucher.id.desc()).all()
    return jsonify({"success": True, "vouchers": [v.to_dict() for v in rows]})


@store_bp.post("/api/admin/vouchers")
@_permission_required("manage_products")
def api_admin_create_voucher():
    data = _json_body()
    code = _safe_str(data.get("code")).upper()
    discount_type = _safe_str(data.get("discount_type") or "fixed").lower()
    value = _parse_float(data.get("value"))
    max_discount_raw = data.get("max_discount")
    max_discount = _parse_float(max_discount_raw) if _safe_str(max_discount_raw) != "" else None
    min_order = _parse_float(data.get("min_order"), 0.0)
    usage_limit_raw = data.get("usage_limit")
    usage_limit = _parse_int(usage_limit_raw) if _safe_str(usage_limit_raw) != "" else None
    expires_at, exp_err = _parse_expiry_datetime(data.get("expires_at"))
    is_active = bool(data.get("is_active", True))
    label = _safe_str(data.get("label"))

    if not code or not re.fullmatch(r"[A-Z0-9_-]{3,40}", code):
        return jsonify(
            {
                "success": False,
                "message": "Mã giảm giá phải gồm 3–40 ký tự chữ in hoa, số, gạch ngang hoặc gạch dưới.",
            }
        ), 400
    if Voucher.query.filter_by(code=code).first():
        return jsonify({"success": False, "message": f"Mã giảm giá '{code}' đã tồn tại."}), 409
    if discount_type not in ("percent", "fixed"):
        return jsonify({"success": False, "message": "Loại giảm giá phải là 'percent' hoặc 'fixed'."}), 400
    if value is None or value <= 0:
        return jsonify({"success": False, "message": "Giá trị giảm phải lớn hơn 0."}), 400
    if discount_type == "percent" and value > 100:
        return jsonify({"success": False, "message": "Giảm theo phần trăm tối đa 100%."}), 400
    if min_order is None or min_order < 0:
        return jsonify({"success": False, "message": "Đơn tối thiểu không được âm."}), 400
    if max_discount_raw not in (None, "") and (max_discount is None or max_discount < 0):
        return jsonify({"success": False, "message": "Mức giảm tối đa không hợp lệ."}), 400
    if usage_limit_raw not in (None, "") and (usage_limit is None or usage_limit < 1):
        return jsonify({"success": False, "message": "Giới hạn số lượt dùng phải >= 1."}), 400
    if exp_err:
        return jsonify({"success": False, "message": exp_err}), 400

    voucher = Voucher(
        code=code,
        discount_type=discount_type,
        value=value,
        max_discount=max_discount if discount_type == "percent" else None,
        min_order=min_order,
        label=label or _format_voucher_label(discount_type, value, max_discount, min_order),
        usage_limit=usage_limit,
        used_count=0,
        expires_at=expires_at,
        is_active=is_active,
    )
    db.session.add(voucher)
    db.session.commit()
    return jsonify({"success": True, "voucher": voucher.to_dict()}), 201


@store_bp.put("/api/admin/vouchers/<int:voucher_id>")
@_permission_required("manage_products")
def api_admin_update_voucher(voucher_id):
    voucher = db.session.get(Voucher, voucher_id)
    if not voucher:
        return jsonify({"success": False, "message": "Không tìm thấy mã giảm giá."}), 404

    data = _json_body()
    if "code" in data:
        new_code = _safe_str(data.get("code")).upper()
        if not new_code or not re.fullmatch(r"[A-Z0-9_-]{3,40}", new_code):
            return jsonify({"success": False, "message": "Mã giảm giá không hợp lệ."}), 400
        dup = Voucher.query.filter(Voucher.code == new_code, Voucher.id != voucher.id).first()
        if dup:
            return jsonify({"success": False, "message": f"Mã giảm giá '{new_code}' đã tồn tại."}), 409
        voucher.code = new_code

    discount_type = (
        _safe_str(data.get("discount_type")).lower()
        if "discount_type" in data
        else voucher.discount_type
    )
    if discount_type not in ("percent", "fixed"):
        return jsonify({"success": False, "message": "Loại giảm giá phải là 'percent' hoặc 'fixed'."}), 400

    value = _parse_float(data.get("value")) if "value" in data else voucher.value
    if value is None or value <= 0 or (discount_type == "percent" and value > 100):
        return jsonify({"success": False, "message": "Giá trị giảm không hợp lệ."}), 400

    min_order = _parse_float(data.get("min_order")) if "min_order" in data else voucher.min_order
    if min_order is None or min_order < 0:
        return jsonify({"success": False, "message": "Đơn tối thiểu không được âm."}), 400

    max_discount = voucher.max_discount
    if "max_discount" in data:
        raw_md = data.get("max_discount")
        if _safe_str(raw_md) == "":
            max_discount = None
        else:
            parsed_md = _parse_float(raw_md)
            if parsed_md is None or parsed_md < 0:
                return jsonify({"success": False, "message": "Mức giảm tối đa không hợp lệ."}), 400
            max_discount = parsed_md

    usage_limit = voucher.usage_limit
    if "usage_limit" in data:
        raw_ul = data.get("usage_limit")
        if _safe_str(raw_ul) == "":
            usage_limit = None
        else:
            parsed_ul = _parse_int(raw_ul)
            if parsed_ul is None or parsed_ul < 1:
                return jsonify({"success": False, "message": "Giới hạn số lượt dùng phải >= 1."}), 400
            usage_limit = parsed_ul

    if "expires_at" in data:
        exp_dt, exp_err = _parse_expiry_datetime(data.get("expires_at"))
        if exp_err:
            return jsonify({"success": False, "message": exp_err}), 400
        voucher.expires_at = exp_dt

    if "is_active" in data:
        voucher.is_active = bool(data.get("is_active"))

    voucher.discount_type = discount_type
    voucher.value = value
    voucher.min_order = min_order
    voucher.max_discount = max_discount if discount_type == "percent" else None

    if "label" in data:
        lbl = _safe_str(data.get("label"))
        voucher.label = lbl or _format_voucher_label(discount_type, value, voucher.max_discount, min_order)

    db.session.commit()
    return jsonify({"success": True, "voucher": voucher.to_dict()})


@store_bp.put("/api/admin/vouchers/<int:voucher_id>/toggle")
@_permission_required("manage_products")
def api_admin_toggle_voucher(voucher_id):
    voucher = db.session.get(Voucher, voucher_id)
    if not voucher:
        return jsonify({"success": False, "message": "Không tìm thấy mã giảm giá."}), 404
    data = _json_body()
    if "is_active" in data and isinstance(data["is_active"], bool):
        voucher.is_active = data["is_active"]
    else:
        voucher.is_active = not voucher.is_active
    db.session.commit()
    return jsonify({"success": True, "voucher": voucher.to_dict()})


@store_bp.delete("/api/admin/vouchers/<int:voucher_id>")
@_permission_required("manage_products")
def api_admin_delete_voucher(voucher_id):
    voucher = db.session.get(Voucher, voucher_id)
    if not voucher:
        return jsonify({"success": False, "message": "Không tìm thấy mã giảm giá."}), 404
    db.session.delete(voucher)
    db.session.commit()
    return jsonify({"success": True, "message": f"Đã xóa mã giảm giá '{voucher.code}'."})
