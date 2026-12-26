
import base64
import os
import re
import uuid
from datetime import datetime, timedelta, timezone
from functools import wraps
from pathlib import Path

from flask import Blueprint, current_app, jsonify, request
from flask_login import current_user, login_required
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from werkzeug.utils import secure_filename

from models import (
    AoDaiProduct,
    StockReceipt,
    StockLog,
    db,
)
from stock_log_service import ghi_nhan_bien_dong_kho


inventory_bp = Blueprint("inventory", __name__)

UPLOAD_DIR = Path(__file__).resolve().parent.parent / "static" / "images" / "aodai"
ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".svg"}
IMAGE_MIME_MAP = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".svg": "image/svg+xml",
}
MAX_IMAGE_UPLOAD_BYTES = 2 * 1024 * 1024  # 2 MB
MAX_CLOUD_INLINE_IMAGE_BYTES = 2 * 1024 * 1024  # 2 MB cho lưu vĩnh viễn trong DB
MANAGED_IMAGE_PREFIX = "/static/images/aodai/"


def _should_use_inline_db_images() -> bool:
    """Lưu ảnh sản phẩm dạng Data URL trực tiếp trong DB ở mọi môi trường thật để không mất khi restart."""
    if current_app.config.get("TESTING"):
        return False
    if os.environ.get("AODAI_DISK_IMAGES", "").strip().lower() in ("1", "true", "yes"):
        return False
    return True


def _is_valid_image_url(url: str) -> bool:
    clean = (url or "").strip()
    if not clean:
        return False
    if clean.startswith(("https://", "http://", "/static/")):
        return len(clean) <= 1000
    if clean.startswith("data:image/"):
        return len(clean) <= 3 * 1024 * 1024
    return False


def _save_product_image_file(file_storage, code_hint: str = "aodai") -> str:
    """Validate and store an uploaded product image (DB Data URL on cloud, static/images/aodai locally)."""
    raw_name = file_storage.filename or ""
    ext = Path(raw_name).suffix.lower()
    safe_name = secure_filename(raw_name)
    if not safe_name or ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise ValueError("Chỉ hỗ trợ ảnh định dạng .jpg, .jpeg, .png, .webp, .gif hoặc .svg.")

    content = file_storage.read()
    if not content:
        raise ValueError("File ảnh bị rỗng.")
    if len(content) > MAX_IMAGE_UPLOAD_BYTES:
        raise ValueError("Dung lượng ảnh vượt quá giới hạn 2MB.")
    if _should_use_inline_db_images():
        if len(content) > MAX_CLOUD_INLINE_IMAGE_BYTES:
            raise ValueError("Ảnh tải lên web online cần dưới 2 MB để lưu vĩnh viễn trong cơ sở dữ liệu.")
        mime = IMAGE_MIME_MAP.get(ext, "image/jpeg")
        b64 = base64.b64encode(content).decode("ascii")
        return f"data:{mime};base64,{b64}"

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    safe_code = re.sub(r"[^A-Za-z0-9_-]+", "", (code_hint or "aodai")).lower() or "aodai"
    unique_name = f"{safe_code}_{uuid.uuid4().hex[:8]}{ext}"
    (UPLOAD_DIR / unique_name).write_bytes(content)
    return f"{MANAGED_IMAGE_PREFIX}{unique_name}"


def _remove_managed_image_if_unused(image_url: str | None, exclude_prod_id: int | None = None) -> None:
    """Delete local managed image file only when no remaining product references it."""
    if not image_url or not image_url.startswith(MANAGED_IMAGE_PREFIX):
        return
    q = AoDaiProduct.query.filter(AoDaiProduct.image_url == image_url)
    if exclude_prod_id is not None:
        q = q.filter(AoDaiProduct.id != exclude_prod_id)
    if q.first():
        return
    target = UPLOAD_DIR / Path(image_url[len(MANAGED_IMAGE_PREFIX):]).name
    try:
        if target.is_file():
            target.unlink()
    except OSError:
        pass


# ==================== HELPER FUNCTIONS ====================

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


def generate_code(prefix: str, model, column_name: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%y%m%d")
    base_count = model.query.count() + 1

    while True:
        candidate = f"{prefix}{stamp}{base_count:03d}"
        exists = model.query.filter(
            getattr(model, column_name) == candidate
        ).first()

        if not exists:
            return candidate

        base_count += 1


def parse_query_date(raw_val):
    if not raw_val:
        return None

    val = raw_val.strip()

    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(val, fmt).date()
        except ValueError:
            continue

    return None


def permission_required(permission: str):
    def decorator(fn):
        @wraps(fn)
        @login_required
        def wrapper(*args, **kwargs):
            if not current_user.has_permission(permission):
                return jsonify({
                    "success": False,
                    "message": "Bạn không có quyền thực hiện thao tác này."
                }), 403

            return fn(*args, **kwargs)

        return wrapper

    return decorator


# ==================== PRODUCTS CRUD ====================

@inventory_bp.get("/api/products")
@login_required
def api_get_products():
    q = (request.args.get("q") or "").strip()
    stock_status = (request.args.get("stock_status") or "").strip().lower()
    sort_by = (request.args.get("sort") or "default").strip().lower()

    query = AoDaiProduct.query

    if q:
        pattern = f"%{q}%"
        query = query.filter(
            or_(
                AoDaiProduct.ma_sp.ilike(pattern),
                AoDaiProduct.ten_sp.ilike(pattern),
                AoDaiProduct.loai_sp.ilike(pattern),
                AoDaiProduct.mau_sac.ilike(pattern),
                AoDaiProduct.chat_lieu.ilike(pattern),
            )
        )

    if stock_status == "out_of_stock":
        query = query.filter(AoDaiProduct.so_luong_ton <= 0)
    elif stock_status == "low_stock":
        query = query.filter(
            AoDaiProduct.so_luong_ton > 0,
            AoDaiProduct.so_luong_ton <= AoDaiProduct.nguong_toi_thieu,
        )
    elif stock_status == "low_or_out":
        query = query.filter(AoDaiProduct.so_luong_ton <= AoDaiProduct.nguong_toi_thieu)
    elif stock_status == "in_stock":
        query = query.filter(AoDaiProduct.so_luong_ton > AoDaiProduct.nguong_toi_thieu)

    sort_map = {
        "price_asc": (AoDaiProduct.gia_ban.asc(), AoDaiProduct.id.asc()),
        "price_desc": (AoDaiProduct.gia_ban.desc(), AoDaiProduct.id.asc()),
        "stock_asc": (AoDaiProduct.so_luong_ton.asc(), AoDaiProduct.id.asc()),
        "stock_desc": (AoDaiProduct.so_luong_ton.desc(), AoDaiProduct.id.asc()),
        "newest": (AoDaiProduct.id.desc(),),
    }
    order_clauses = sort_map.get(sort_by, (AoDaiProduct.id.asc(),))
    items = query.order_by(*order_clauses).all()

    all_products = AoDaiProduct.query.all()
    out_count = sum(1 for p in all_products if p.so_luong_ton <= 0)
    low_count = sum(1 for p in all_products if 0 < p.so_luong_ton <= p.nguong_toi_thieu)
    in_count = sum(1 for p in all_products if p.so_luong_ton > p.nguong_toi_thieu)

    return jsonify({
        "success": True,
        "products": [p.to_dict() for p in items],
        "summary": {
            "total": len(all_products),
            "in_stock": in_count,
            "low_stock": low_count,
            "out_of_stock": out_count,
            "low_or_out": low_count + out_count,
        },
    })


@inventory_bp.post("/api/products")
@permission_required("manage_products")
def api_create_product():
    data = json_body()

    ma_sp = (data.get("ma_sp") or "").strip().upper()
    ten_sp = (data.get("ten_sp") or "").strip()

    if len(ma_sp) > 30:
        return jsonify({
            "success": False,
            "message": "Mã sản phẩm không được vượt quá 30 ký tự."
        }), 400

    if not ma_sp or not ten_sp:
        return jsonify({
            "success": False,
            "message": "Mã sản phẩm và tên sản phẩm không được để trống."
        }), 400

    if AoDaiProduct.query.filter_by(ma_sp=ma_sp).first():
        return jsonify({
            "success": False,
            "message": f"Mã sản phẩm '{ma_sp}' đã tồn tại."
        }), 409

    gia_ban = parse_float(data.get("gia_ban"))
    gia_nhap = parse_float(data.get("gia_nhap"), 0)
    so_luong_ton = parse_int(data.get("so_luong_ton"), 0)
    nguong_toi_thieu = parse_int(data.get("nguong_toi_thieu"), 5)

    if (
        gia_ban is None or gia_ban <= 0
        or gia_nhap is None or gia_nhap < 0
        or so_luong_ton is None or so_luong_ton < 0
        or nguong_toi_thieu is None or nguong_toi_thieu < 0
    ):
        return jsonify({
            "success": False,
            "message": "Giá bán phải > 0, giá nhập không được âm và số lượng/ngưỡng không được âm."
        }), 400

    raw_image_url = (data.get("image_url") or "").strip()
    if raw_image_url and not _is_valid_image_url(raw_image_url):
        return jsonify({
            "success": False,
            "message": "Đường dẫn ảnh không hợp lệ (hỗ trợ http://, https://, /static/... hoặc ảnh upload dưới 2MB).",
        }), 400

    prod = AoDaiProduct(
        ma_sp=ma_sp,
        ten_sp=ten_sp,
        loai_sp=(data.get("loai_sp") or "Áo dài truyền thống").strip(),
        chat_lieu=(data.get("chat_lieu") or "Lụa tơ tằm").strip(),
        kich_co=(data.get("kich_co") or "M").strip().upper(),
        mau_sac=(data.get("mau_sac") or "Đỏ son").strip(),
        mau_hex=(data.get("mau_hex") or "#8b1e24").strip(),
        image_url=raw_image_url or None,
        gia_ban=gia_ban,
        gia_nhap=gia_nhap,
        so_luong_ton=so_luong_ton,
        nguong_toi_thieu=nguong_toi_thieu,
        trang_thai=(data.get("trang_thai") or "Đang kinh doanh").strip(),
        mo_ta=(data.get("mo_ta") or "").strip(),
    )

    db.session.add(prod)

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({
            "success": False,
            "message": "Mã sản phẩm đã tồn tại hoặc dữ liệu bị trùng."
        }), 409

    return jsonify({
        "success": True,
        "product": prod.to_dict()
    }), 201


@inventory_bp.put("/api/products/<int:prod_id>")
@permission_required("manage_products")
def api_update_product(prod_id):
    prod = db.session.get(AoDaiProduct, prod_id)

    if not prod:
        return jsonify({
            "success": False,
            "message": "Không tìm thấy sản phẩm."
        }), 404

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

    old_image_url = prod.image_url
    if "image_url" in data:
        candidate_img = str(data["image_url"] or "").strip()
        if candidate_img and not _is_valid_image_url(candidate_img):
            return jsonify({
                "success": False,
                "message": "Đường dẫn ảnh không hợp lệ (hỗ trợ http://, https://, /static/... hoặc ảnh upload dưới 2MB).",
            }), 400
        prod.image_url = candidate_img or None

    if "gia_ban" in data:
        val = parse_float(data["gia_ban"])
        if val is None or val <= 0:
            return jsonify({
                "success": False,
                "message": "Giá bán phải > 0."
            }), 400
        prod.gia_ban = val

    if "gia_nhap" in data:
        val = parse_float(data["gia_nhap"])
        if val is None or val < 0:
            return jsonify({
                "success": False,
                "message": "Giá nhập không được âm."
            }), 400
        prod.gia_nhap = val

    if "so_luong_ton" in data:
        val = parse_int(data["so_luong_ton"])
        if val is None or val < 0:
            return jsonify({
                "success": False,
                "message": "Số lượng tồn không được âm."
            }), 400
        prod.so_luong_ton = val

    if "nguong_toi_thieu" in data:
        val = parse_int(data["nguong_toi_thieu"])
        if val is None or val < 0:
            return jsonify({
                "success": False,
                "message": "Ngưỡng tối thiểu không được âm."
            }), 400
        prod.nguong_toi_thieu = val

    if "trang_thai" in data:
        prod.trang_thai = str(
            data["trang_thai"] or "Đang kinh doanh"
        ).strip()

    if "mo_ta" in data:
        prod.mo_ta = str(data["mo_ta"] or "").strip()

    db.session.commit()
    if old_image_url and old_image_url != prod.image_url:
        _remove_managed_image_if_unused(old_image_url, exclude_prod_id=prod.id)

    return jsonify({
        "success": True,
        "product": prod.to_dict()
    })


@inventory_bp.post("/api/products/upload-image")
@permission_required("manage_products")
def api_upload_product_image():
    """Upload a product image file from the user's computer."""
    file_storage = request.files.get("image")
    if not file_storage or not file_storage.filename:
        return jsonify({
            "success": False,
            "message": "Vui lòng chọn file ảnh để tải lên."
        }), 400

    code_hint = (request.form.get("ma_sp") or "aodai").strip()
    try:
        image_url = _save_product_image_file(file_storage, code_hint=code_hint)
    except ValueError as exc:
        return jsonify({"success": False, "message": str(exc)}), 400

    return jsonify({
        "success": True,
        "image_url": image_url,
        "message": "Đã tải ảnh sản phẩm lên thành công."
    }), 201


@inventory_bp.post("/api/products/<int:prod_id>/image")
@permission_required("manage_products")
def api_set_product_image(prod_id):
    """Upload an image file or assign an image_url directly to an existing product."""
    prod = db.session.get(AoDaiProduct, prod_id)
    if not prod:
        return jsonify({
            "success": False,
            "message": "Không tìm thấy sản phẩm."
        }), 404

    file_storage = request.files.get("image")
    if file_storage and file_storage.filename:
        try:
            new_url = _save_product_image_file(file_storage, code_hint=prod.ma_sp or f"sp{prod.id}")
        except ValueError as exc:
            return jsonify({"success": False, "message": str(exc)}), 400
    else:
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            payload = request.form.to_dict()
        candidate_url = (payload.get("image_url") or "").strip()
        if not _is_valid_image_url(candidate_url):
            return jsonify({
                "success": False,
                "message": "Vui lòng chọn file ảnh hợp lệ hoặc nhập URL ảnh (http://, https://, /static/...).",
            }), 400
        new_url = candidate_url

    old_url = prod.image_url
    prod.image_url = new_url
    db.session.commit()
    if old_url != new_url:
        _remove_managed_image_if_unused(old_url, exclude_prod_id=prod.id)

    return jsonify({
        "success": True,
        "image_url": new_url,
        "product": prod.to_dict(),
        "message": f"Đã cập nhật ảnh cho {prod.ma_sp}."
    })

# ==================== DUPLICATE PRODUCT ====================

@inventory_bp.post("/api/products/<int:prod_id>/duplicate")
@permission_required("manage_products")
def api_duplicate_product(prod_id):
    original = db.session.get(AoDaiProduct, prod_id)

    if not original:
        return jsonify({
            "success": False,
            "message": "Không tìm thấy sản phẩm."
        }), 404

    data = json_body()

    ma_sp = (data.get("ma_sp") or "").strip().upper()
    kich_co = (data.get("kich_co") or "").strip().upper()
    mau_sac = (data.get("mau_sac") or "").strip()

    if not ma_sp or not kich_co or not mau_sac:
        return jsonify({
            "success": False,
            "message": "Vui lòng nhập mã sản phẩm, kích cỡ và màu sắc."
        }), 400

    if len(ma_sp) > 30:
        return jsonify({
            "success": False,
            "message": "Mã sản phẩm không được vượt quá 30 ký tự."
        }), 400

    if AoDaiProduct.query.filter_by(ma_sp=ma_sp).first():
        return jsonify({
            "success": False,
            "message": f"Mã sản phẩm '{ma_sp}' đã tồn tại."
        }), 409

    new_product = AoDaiProduct(
        ma_sp=ma_sp,
        ten_sp=original.ten_sp,
        loai_sp=original.loai_sp,
        chat_lieu=original.chat_lieu,
        kich_co=kich_co,
        mau_sac=mau_sac,
        mau_hex=(data.get("mau_hex") or original.mau_hex).strip(),
        image_url=original.image_url,
        gia_ban=original.gia_ban,
        gia_nhap=original.gia_nhap,
        so_luong_ton=0,
        nguong_toi_thieu=original.nguong_toi_thieu,
        trang_thai=original.trang_thai,
        mo_ta=original.mo_ta
    )

    db.session.add(new_product)

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({
            "success": False,
            "message": "Mã sản phẩm đã tồn tại hoặc dữ liệu bị trùng."
        }), 409

    return jsonify({
        "success": True,
        "message": "Nhân bản sản phẩm thành công.",
        "product": new_product.to_dict()
    }), 201

@inventory_bp.put("/api/products/<int:prod_id>/threshold")
@permission_required("manage_inventory")
def api_update_threshold(prod_id):
    prod = db.session.get(AoDaiProduct, prod_id)

    if not prod:
        return jsonify({
            "success": False,
            "message": "Không tìm thấy sản phẩm."
        }), 404

    val = parse_int(json_body().get("nguong_toi_thieu"))

    if val is None or val < 0:
        return jsonify({
            "success": False,
            "message": "Ngưỡng tồn kho tối thiểu không hợp lệ."
        }), 400

    prod.nguong_toi_thieu = val
    db.session.commit()

    return jsonify({
        "success": True,
        "product": prod.to_dict()
    })


@inventory_bp.delete("/api/products/<int:prod_id>")
@permission_required("manage_products")
def api_delete_product(prod_id):
    prod = db.session.get(AoDaiProduct, prod_id)

    if not prod:
        return jsonify({
            "success": False,
            "message": "Không tìm thấy sản phẩm."
        }), 404

    if prod.order_items or prod.phieu_nhaps:
        return jsonify({
            "success": False,
            "message": "Không thể xóa sản phẩm đã có đơn hàng hoặc phiếu nhập."
        }), 400

    old_url = prod.image_url
    prod_id_val = prod.id
    db.session.delete(prod)
    db.session.commit()
    _remove_managed_image_if_unused(old_url, exclude_prod_id=prod_id_val)

    return jsonify({
        "success": True,
        "message": "Đã xóa sản phẩm."
    })


# =========================================================
# STOCK RECEIPTS (NHẬP HÀNG)
# =========================================================

@inventory_bp.get("/api/stock-receipts")
@login_required
def api_get_receipts():
    nha_cung_cap = (request.args.get("nha_cung_cap") or "").strip()

    from_date = parse_query_date(request.args.get("from_date"))
    to_date = parse_query_date(request.args.get("to_date"))

    if from_date and to_date and from_date > to_date:
        return jsonify({
            "success": False,
            "message": "Ngày bắt đầu không được lớn hơn ngày kết thúc."
        }), 400

    query = StockReceipt.query

    if nha_cung_cap:
        query = query.filter(
            StockReceipt.nha_cung_cap.ilike(f"%{nha_cung_cap}%")
        )

    if from_date:
        query = query.filter(
            db.func.cast(StockReceipt.ngay_nhap, db.Date) >= from_date
        )

    if to_date:
        query = query.filter(
            db.func.cast(StockReceipt.ngay_nhap, db.Date) <= to_date
        )

    rows = query.order_by(
        StockReceipt.ngay_nhap.desc(),
        StockReceipt.id.desc()
    ).all()

    total_qty = sum(int(r.so_luong_nhap or 0) for r in rows)
    total_amount = round(sum(float(r.tong_tien or 0) for r in rows), 2)

    return jsonify({
        "success": True,
        "receipts": [r.to_dict() for r in rows],
        "summary": {
            "total_receipts": len(rows),
            "total_quantity": total_qty,
            "total_amount": total_amount,
        },
    })


@inventory_bp.post("/api/stock-receipts")
@permission_required("manage_inventory")
def api_create_receipt():
    data = json_body()

    ma_phieu = (
        (data.get("ma_phieu") or "").strip().upper()
        or generate_code("PN", StockReceipt, "ma_phieu")
    )

    if len(ma_phieu) > 30:
        return jsonify({
            "success": False,
            "message": "Mã phiếu nhập không được vượt quá 30 ký tự."
        }), 400

    nha_cung_cap = (data.get("nha_cung_cap") or "").strip()
    product_id = parse_int(data.get("product_id"))

    if not nha_cung_cap or product_id is None:
        return jsonify({
            "success": False,
            "message": "Thiếu nhà cung cấp hoặc sản phẩm."
        }), 400

    if StockReceipt.query.filter_by(ma_phieu=ma_phieu).first():
        return jsonify({
            "success": False,
            "message": f"Mã phiếu '{ma_phieu}' đã tồn tại."
        }), 409

    prod = db.session.get(AoDaiProduct, product_id)

    if not prod:
        return jsonify({
            "success": False,
            "message": "Không tìm thấy sản phẩm."
        }), 404

    sl = parse_int(data.get("so_luong_nhap"))
    don_gia = parse_float(data.get("don_gia_nhap"))

    if sl is None or sl <= 0 or don_gia is None or don_gia < 0:
        return jsonify({
            "success": False,
            "message": "Số lượng nhập phải > 0 và đơn giá không được âm."
        }), 400

    tong_tien = sl * don_gia
    ton_truoc = prod.so_luong_ton

    prod.so_luong_ton += sl
    prod.gia_nhap = don_gia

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

    ghi_nhan_bien_dong_kho(
        prod=prod,
        loai_bien_dong="NHAP_KHO",
        so_luong_thay_doi=sl,
        ton_truoc=ton_truoc,
        ma_tham_chieu=ma_phieu,
        ghi_chu="Nhập hàng từ nhà cung cấp",
        user_id=current_user.id
    )

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({
            "success": False,
            "message": "Mã phiếu nhập đã tồn tại hoặc dữ liệu bị trùng."
        }), 409

    return jsonify({
        "success": True,
        "receipt": receipt.to_dict()
    }), 201

# =========================================================
# DELETE STOCK RECEIPT
# =========================================================

@inventory_bp.delete("/api/stock-receipts/<int:receipt_id>")
@permission_required("manage_inventory")
def api_delete_receipt(receipt_id):
    # Tìm phiếu nhập cần xóa
    receipt = db.session.get(StockReceipt, receipt_id)

    if not receipt:
        return jsonify({
            "success": False,
            "message": "Không tìm thấy phiếu nhập kho."
        }), 404

    # Tìm sản phẩm liên quan
    prod = db.session.get(AoDaiProduct, receipt.product_id)

    if not prod:
        return jsonify({
            "success": False,
            "message": "Không tìm thấy sản phẩm liên quan."
        }), 404

    # Kiểm tra tồn kho trước khi hoàn tác phiếu nhập
    if prod.so_luong_ton < receipt.so_luong_nhap:
        return jsonify({
            "success": False,
            "message": "Không thể xóa phiếu nhập vì số lượng tồn kho hiện tại không đủ để hoàn tác."
        }), 400

    # Lưu thông tin trước khi xóa
    ma_phieu = receipt.ma_phieu
    so_luong = receipt.so_luong_nhap

    # Ghi nhận tồn kho trước khi thay đổi
    ton_truoc = prod.so_luong_ton

    # Hoàn tác số lượng đã nhập
    prod.so_luong_ton -= so_luong

    # Ghi nhận lịch sử điều chỉnh kho
    ghi_nhan_bien_dong_kho(
        prod=prod,
        loai_bien_dong="HUY_NHAP_KHO",
        so_luong_thay_doi=-so_luong,
        ton_truoc=ton_truoc,
        ma_tham_chieu=ma_phieu,
        ghi_chu=f"Hủy phiếu nhập {ma_phieu}",
        user_id=current_user.id
    )

    # Xóa phiếu nhập
    db.session.delete(receipt)

    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        return jsonify({
            "success": False,
            "message": "Không thể xóa phiếu nhập. Vui lòng thử lại."
        }), 500

    return jsonify({
        "success": True,
        "message": f"Đã xóa phiếu nhập {ma_phieu} thành công."
    })



# =========================================================
# STOCK LOGS (LỊCH SỬ BIẾN ĐỘNG KHO)
# =========================================================

@inventory_bp.get("/api/stock-logs")
@permission_required("manage_inventory")
def api_get_stock_logs():
    query = StockLog.query

    loai = (request.args.get("loai") or "").strip()
    q = (request.args.get("q") or "").strip()
    tu_ngay = (request.args.get("tu_ngay") or "").strip()
    den_ngay = (request.args.get("den_ngay") or "").strip()

    page = max(parse_int(request.args.get("page")) or 1, 1)
    per_page = min(max(parse_int(request.args.get("per_page")) or 20, 1), 100)

    if loai == "HUY_NHAP_KHO":
        query = query.filter(StockLog.loai_bien_dong.in_(["HUY_NHAP_KHO", "XOA_PHIEU_NHAP"]))
    elif loai == "HUY_DON":
        query = query.filter(StockLog.loai_bien_dong.in_(["HUY_DON", "HOAN_KHO_HUY_DON"]))
    elif loai:
        query = query.filter(StockLog.loai_bien_dong == loai)

    if q:
        pattern = f"%{q}%"
        query = query.filter(
            or_(
                StockLog.ma_sp.ilike(pattern),
                StockLog.ten_sp.ilike(pattern),
                StockLog.ma_tham_chieu.ilike(pattern)
            )
        )

    if tu_ngay:
        try:
            ngay_bat_dau = datetime.strptime(tu_ngay, "%Y-%m-%d")
            query = query.filter(StockLog.thoi_gian >= ngay_bat_dau)
        except ValueError:
            return jsonify({
                "success": False,
                "message": "Ngày bắt đầu không hợp lệ."
            }), 400

    if den_ngay:
        try:
            ngay_ket_thuc = datetime.strptime(
                den_ngay, "%Y-%m-%d"
            ) + timedelta(days=1)

            query = query.filter(StockLog.thoi_gian < ngay_ket_thuc)
        except ValueError:
            return jsonify({
                "success": False,
                "message": "Ngày kết thúc không hợp lệ."
            }), 400

    pagination = query.order_by(
        StockLog.thoi_gian.desc(),
        StockLog.id.desc()
    ).paginate(
        page=page,
        per_page=per_page,
        error_out=False
    )

    all_logs = StockLog.query.with_entities(StockLog.loai_bien_dong).all()
    type_counts = {
        "total": len(all_logs),
        "NHAP_KHO": 0,
        "BAN_ONLINE": 0,
        "BAN_TAI_QUAY": 0,
        "HUY_DON": 0,
        "HUY_NHAP_KHO": 0,
    }
    for (kind,) in all_logs:
        if kind in ("HUY_DON", "HOAN_KHO_HUY_DON"):
            type_counts["HUY_DON"] += 1
        elif kind in ("HUY_NHAP_KHO", "XOA_PHIEU_NHAP"):
            type_counts["HUY_NHAP_KHO"] += 1
        elif kind in type_counts:
            type_counts[kind] += 1

    return jsonify({
        "success": True,
        "logs": [log.to_dict() for log in pagination.items],
        "summary": type_counts,
        "pagination": {
            "page": pagination.page,
            "per_page": pagination.per_page,
            "total": pagination.total,
            "pages": pagination.pages
        }
    })
