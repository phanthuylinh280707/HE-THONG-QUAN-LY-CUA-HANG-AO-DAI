import base64
import os
import uuid
from functools import wraps
from pathlib import Path

from flask import Blueprint, current_app, jsonify, request
from flask_login import current_user, login_required
from werkzeug.utils import secure_filename

from models import BANNER_THEMES, HeroBanner, db

banners_bp = Blueprint("banners", __name__)

BANNER_DIR = Path(__file__).resolve().parent.parent / "static" / "images" / "banners"
ALLOWED_BANNER_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
BANNER_MIME_MAP = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
}
MAX_BANNER_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_BANNER_CLOUD_BYTES = 2 * 1024 * 1024  # 2 MB
CUSTOM_BANNER_PREFIX = "/static/images/banners/custom_"

DEFAULT_BANNER_SLIDES = [
    {
        "badge": "🌸 Bộ Sưu Tập Xuân 2026",
        "title": "Áo Dài Tết Rực Rỡ & Cách Tân",
        "description": (
            "Sắc mai đào, gấm hoa và lụa tơ tằm thêu tay tinh xảo tôn vinh nét đẹp rạng rỡ "
            "ngày đầu xuân. Giao hàng toàn quốc, kiểm tra trước khi thanh toán."
        ),
        "cta_label": "Khám phá BST Tết →",
        "cta_category": "Áo dài cách tân",
        "theme": "theme-tet",
        "image_url": "/static/images/banners/hero_tet.jpg",
        "sort_order": 1,
        "is_active": True,
    },
    {
        "badge": "💍 Bộ Sưu Tập Cưới Hỏi",
        "title": "Áo Dài Cưới Son Sắc & Sang Trọng",
        "description": (
            "Gấm Thượng Hải dệt phượng hoàng cùng lụa tơ tằm đính kết thủ công cho ngày trọng đại "
            "thêm lộng lẫy. Tư vấn và chỉnh sửa số đo tận tâm."
        ),
        "cta_label": "Xem BST Cưới Hỏi →",
        "cta_category": "Áo dài cưới hỏi",
        "theme": "theme-wedding",
        "image_url": "/static/images/banners/hero_wedding.jpg",
        "sort_order": 2,
        "is_active": True,
    },
    {
        "badge": "🏛️ Di Sản Thủ Công Việt",
        "title": "Áo Dài Truyền Thống & Tơ Lụa Cổ Điển",
        "description": (
            "Phom dáng chít eo cổ điển chuẩn mực trên nền lụa Hà Đông mềm mại, gìn giữ trọn vẹn "
            "hồn Việt qua từng đường kim mũi chỉ thủ công."
        ),
        "cta_label": "Xem BST Truyền Thống →",
        "cta_category": "Áo dài truyền thống",
        "theme": "theme-heritage",
        "image_url": "/static/images/banners/hero_heritage.jpg",
        "sort_order": 3,
        "is_active": True,
    },
]


def _json_body() -> dict:
    raw = request.get_json(silent=True)
    return raw if isinstance(raw, dict) else {}


def _permission_required(permission: str):
    def decorator(fn):
        @wraps(fn)
        @login_required
        def wrapper(*args, **kwargs):
            if not current_user.has_permission(permission):
                return jsonify(
                    {"success": False, "message": "Bạn không có quyền quản lý banner."}
                ), 403
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def _should_use_inline_db_images() -> bool:
    db_uri = (
        (current_app.config.get("SQLALCHEMY_DATABASE_URI") or "")
        if current_app
        else ""
    )
    is_cloud_or_pg = (
        os.name != "nt"
        or os.environ.get("DATABASE_URL", "").startswith(("postgres://", "postgresql"))
        or db_uri.startswith("postgresql")
    )
    return is_cloud_or_pg and not current_app.config.get("TESTING")


def _is_valid_banner_image_url(url: str) -> bool:
    clean = (url or "").strip()
    if not clean:
        return True  # Cho phép dùng nền gradient mặc định theo theme
    if clean.startswith(("https://", "http://", "/static/")):
        return len(clean) <= 1000
    if clean.startswith("data:image/"):
        return len(clean) <= 3 * 1024 * 1024
    return False


def _save_banner_image_file(file_storage) -> str:
    raw_name = file_storage.filename or ""
    ext = Path(raw_name).suffix.lower()
    safe_name = secure_filename(raw_name)
    if not safe_name or ext not in ALLOWED_BANNER_EXTENSIONS:
        raise ValueError("Chỉ hỗ trợ ảnh banner định dạng .jpg, .jpeg, .png, .webp hoặc .gif.")

    content = file_storage.read()
    if not content:
        raise ValueError("File ảnh banner bị rỗng.")
    if len(content) > MAX_BANNER_UPLOAD_BYTES:
        raise ValueError("Dung lượng ảnh banner vượt quá giới hạn 5MB.")

    if _should_use_inline_db_images():
        if len(content) > MAX_BANNER_CLOUD_BYTES:
            raise ValueError("Ảnh banner tải lên web online cần dưới 2MB để lưu bền vững trong DB.")
        mime = BANNER_MIME_MAP.get(ext, "image/jpeg")
        b64 = base64.b64encode(content).decode("ascii")
        return f"data:{mime};base64,{b64}"

    BANNER_DIR.mkdir(parents=True, exist_ok=True)
    unique_name = f"custom_{uuid.uuid4().hex[:10]}{ext}"
    (BANNER_DIR / unique_name).write_bytes(content)
    return f"/static/images/banners/{unique_name}"


def _remove_custom_banner_image_if_unused(image_url: str | None, exclude_slide_id: int | None = None) -> None:
    if not image_url or not image_url.startswith(CUSTOM_BANNER_PREFIX):
        return
    q = HeroBanner.query.filter(HeroBanner.image_url == image_url)
    if exclude_slide_id is not None:
        q = q.filter(HeroBanner.id != exclude_slide_id)
    if q.first():
        return
    target = BANNER_DIR / Path(image_url).name
    try:
        if target.is_file():
            target.unlink()
    except OSError:
        pass


def seed_default_banners() -> None:
    """Khởi tạo 3 cảnh Hero Banner mặc định (Tết / Cưới hỏi / Truyền thống) nếu bảng đang trống."""
    if HeroBanner.query.first():
        return
    for spec in DEFAULT_BANNER_SLIDES:
        db.session.add(HeroBanner(**spec))


@banners_bp.get("/api/store/banners")
def api_store_banners():
    slides = (
        HeroBanner.query.filter(HeroBanner.is_active.is_(True))
        .order_by(HeroBanner.sort_order.asc(), HeroBanner.id.asc())
        .all()
    )
    return jsonify({"success": True, "banners": [s.to_dict() for s in slides]})


@banners_bp.get("/api/banners")
@_permission_required("manage_products")
def api_admin_get_banners():
    slides = HeroBanner.query.order_by(HeroBanner.sort_order.asc(), HeroBanner.id.asc()).all()
    return jsonify({"success": True, "banners": [s.to_dict() for s in slides]})


@banners_bp.post("/api/banners")
@_permission_required("manage_products")
def api_create_banner():
    data = _json_body()
    title = str(data.get("title") or "").strip()
    if not title or len(title) > 180:
        return jsonify({"success": False, "message": "Tiêu đề banner không được trống (tối đa 180 ký tự)."}), 400

    badge = str(data.get("badge") or "✨ Bộ Sưu Tập Mới").strip()[:100]
    description = str(data.get("description") or "").strip()[:500]
    cta_label = str(data.get("cta_label") or "Khám phá ngay →").strip()[:80]
    cta_category = str(data.get("cta_category") or "").strip()[:80]
    theme = str(data.get("theme") or "theme-tet").strip()
    if theme not in BANNER_THEMES:
        theme = "theme-tet"

    image_url = str(data.get("image_url") or "").strip()
    if not _is_valid_banner_image_url(image_url):
        return jsonify({"success": False, "message": "Link ảnh banner không hợp lệ."}), 400

    try:
        sort_order = int(data.get("sort_order") or (HeroBanner.query.count() + 1))
    except (TypeError, ValueError):
        sort_order = HeroBanner.query.count() + 1

    is_active = bool(data.get("is_active", True))

    slide = HeroBanner(
        badge=badge or "✨ Bộ Sưu Tập Mới",
        title=title,
        description=description,
        cta_label=cta_label or "Khám phá ngay →",
        cta_category=cta_category,
        theme=theme,
        image_url=image_url or None,
        sort_order=max(1, sort_order),
        is_active=is_active,
    )
    db.session.add(slide)
    db.session.commit()
    return jsonify({"success": True, "message": "Đã thêm cảnh mới cho Hero Banner!", "banner": slide.to_dict()}), 201


@banners_bp.put("/api/banners/<int:slide_id>")
@_permission_required("manage_products")
def api_update_banner(slide_id: int):
    slide = db.session.get(HeroBanner, slide_id)
    if not slide:
        return jsonify({"success": False, "message": "Không tìm thấy cảnh banner."}), 404

    data = _json_body()
    if "title" in data:
        title = str(data.get("title") or "").strip()
        if not title or len(title) > 180:
            return jsonify({"success": False, "message": "Tiêu đề banner không được trống."}), 400
        slide.title = title

    if "badge" in data:
        slide.badge = str(data.get("badge") or "").strip()[:100] or "✨ Bộ Sưu Tập"
    if "description" in data:
        slide.description = str(data.get("description") or "").strip()[:500]
    if "cta_label" in data:
        slide.cta_label = str(data.get("cta_label") or "").strip()[:80] or "Khám phá ngay →"
    if "cta_category" in data:
        slide.cta_category = str(data.get("cta_category") or "").strip()[:80]
    if "theme" in data:
        theme = str(data.get("theme") or "theme-tet").strip()
        if theme in BANNER_THEMES:
            slide.theme = theme

    old_url = slide.image_url
    if "image_url" in data:
        image_url = str(data.get("image_url") or "").strip()
        if not _is_valid_banner_image_url(image_url):
            return jsonify({"success": False, "message": "Link ảnh banner không hợp lệ."}), 400
        slide.image_url = image_url or None

    if "sort_order" in data:
        try:
            slide.sort_order = max(1, int(data.get("sort_order")))
        except (TypeError, ValueError):
            pass

    if "is_active" in data:
        new_active = bool(data.get("is_active"))
        if not new_active and slide.is_active:
            other_active = HeroBanner.query.filter(
                HeroBanner.id != slide.id, HeroBanner.is_active.is_(True)
            ).count()
            if other_active == 0:
                return jsonify({"success": False, "message": "Cần giữ ít nhất 1 cảnh banner đang hiển thị."}), 400
        slide.is_active = new_active

    db.session.commit()
    if old_url and old_url != slide.image_url:
        _remove_custom_banner_image_if_unused(old_url, exclude_slide_id=slide.id)

    return jsonify({"success": True, "message": "Đã cập nhật cảnh banner!", "banner": slide.to_dict()})


@banners_bp.post("/api/banners/upload-image")
@_permission_required("manage_products")
def api_upload_banner_image():
    file_storage = request.files.get("image")
    if not file_storage or not file_storage.filename:
        return jsonify({"success": False, "message": "Vui lòng chọn file ảnh banner để tải lên."}), 400

    try:
        image_url = _save_banner_image_file(file_storage)
    except ValueError as exc:
        return jsonify({"success": False, "message": str(exc)}), 400

    return jsonify({"success": True, "image_url": image_url, "message": "Đã tải ảnh banner lên thành công!"}), 201


@banners_bp.post("/api/banners/<int:slide_id>/image")
@_permission_required("manage_products")
def api_set_banner_slide_image(slide_id: int):
    slide = db.session.get(HeroBanner, slide_id)
    if not slide:
        return jsonify({"success": False, "message": "Không tìm thấy cảnh banner."}), 404

    file_storage = request.files.get("image")
    if file_storage and file_storage.filename:
        try:
            new_url = _save_banner_image_file(file_storage)
        except ValueError as exc:
            return jsonify({"success": False, "message": str(exc)}), 400
    else:
        payload = _json_body()
        candidate = str(payload.get("image_url") or "").strip()
        if not candidate or not _is_valid_banner_image_url(candidate):
            return jsonify({"success": False, "message": "Vui lòng chọn ảnh hoặc nhập URL ảnh hợp lệ."}), 400
        new_url = candidate

    old_url = slide.image_url
    slide.image_url = new_url
    db.session.commit()
    if old_url and old_url != new_url:
        _remove_custom_banner_image_if_unused(old_url, exclude_slide_id=slide.id)

    return jsonify({"success": True, "image_url": new_url, "banner": slide.to_dict(), "message": "Đã cập nhật ảnh cho cảnh banner!"})


@banners_bp.delete("/api/banners/<int:slide_id>")
@_permission_required("manage_products")
def api_delete_banner(slide_id: int):
    slide = db.session.get(HeroBanner, slide_id)
    if not slide:
        return jsonify({"success": False, "message": "Không tìm thấy cảnh banner."}), 404

    if slide.is_active:
        other_active = HeroBanner.query.filter(
            HeroBanner.id != slide.id, HeroBanner.is_active.is_(True)
        ).count()
        if other_active == 0:
            return jsonify({"success": False, "message": "Không thể xóa cảnh banner đang hiển thị cuối cùng."}), 400

    old_url = slide.image_url
    db.session.delete(slide)
    db.session.commit()
    _remove_custom_banner_image_if_unused(old_url)
    return jsonify({"success": True, "message": "Đã xóa cảnh banner thành công."})
