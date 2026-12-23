"""
Công cụ & Blueprint quản lý, thêm ảnh minh họa cho từng bộ Áo Dài (1 file độc lập).

Tính năng:
  - Upload ảnh trực tiếp từ máy tính (.jpg, .jpeg, .png, .webp, .gif, .svg, tối đa 2MB)
    vào thư mục `static/images/aodai/` và tự động lưu `image_url` vào DB.
  - Gán ảnh minh họa bằng đường dẫn URL (`http://`, `https://`, `/static/...`).
  - Tự động tạo ảnh minh họa SVG theo đúng màu sắc, chất liệu, mã SP cho các bộ áo dài chưa có ảnh.
  - Gán hàng loạt ảnh theo mã sản phẩm hoặc qua giao diện Web trực quan tại `/them-anh-ao-dai`.

Cách dùng nhanh (Windows PowerShell):
  1) Mở giao diện Web thêm ảnh (chạy cùng cả Cửa hàng):
       $env:DATABASE_URL="sqlite:///quan_ly_cua_hang_ao_dai_v2.db"
       python them_anh_ao_dai.py
     Sau đó mở trình duyệt: http://127.0.0.1:5000/them-anh-ao-dai

  2) Tự động tạo ảnh minh họa mẫu cho toàn bộ áo dài chưa có ảnh:
       python them_anh_ao_dai.py --seed

  3) Gán ảnh cho 1 mã áo dài cụ thể (từ URL hoặc file trên máy):
       python them_anh_ao_dai.py --set AD001 https://example.com/ao-dai-tim.jpg
       python them_anh_ao_dai.py --set AD001 C:\\Users\\admin\\Pictures\\ad001.jpg

  4) Xem danh sách áo dài & trạng thái ảnh hiện tại:
       python them_anh_ao_dai.py --list
"""

from __future__ import annotations

import argparse
import html
import os
import re
import shutil
import uuid
from pathlib import Path

from flask import Blueprint, jsonify, render_template_string, request
from werkzeug.utils import secure_filename

from models import AoDaiProduct, db

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "static" / "images" / "aodai"
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".svg"}
MAX_UPLOAD_BYTES = 2 * 1024 * 1024  # 2 MB

ao_dai_image_bp = Blueprint("ao_dai_image_manager", __name__)


# =========================================================
# HELPER UTILITIES
# =========================================================

def _ensure_upload_dir() -> Path:
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    return UPLOAD_DIR


def _is_allowed_filename(filename: str) -> bool:
    ext = Path(filename or "").suffix.lower()
    return ext in ALLOWED_EXTENSIONS


def _is_valid_image_url(url: str) -> bool:
    clean = (url or "").strip()
    if not clean or len(clean) > 500:
        return False
    return clean.startswith(("https://", "http://", "/static/"))


def _safe_hex_color(raw: str | None) -> str:
    val = (raw or "").strip()
    if re.fullmatch(r"#[0-9a-fA-F]{6}", val):
        return val
    return "#8b1e24"


def _darken_hex(hex_color: str, factor: float = 0.55) -> str:
    c = _safe_hex_color(hex_color).lstrip("#")
    r = max(0, min(255, int(int(c[0:2], 16) * factor)))
    g = max(0, min(255, int(int(c[2:4], 16) * factor)))
    b = max(0, min(255, int(int(c[4:6], 16) * factor)))
    return f"#{r:02x}{g:02x}{b:02x}"


def _remove_local_image_if_managed(image_url: str | None) -> None:
    """Xóa file ảnh cũ nếu file đó nằm trong thư mục quản lý `static/images/aodai/`."""
    prefix = "/static/images/aodai/"
    if not image_url or not image_url.startswith(prefix):
        return
    filename = Path(image_url[len(prefix):]).name
    target = UPLOAD_DIR / filename
    try:
        if target.is_file():
            target.unlink()
    except OSError:
        pass


def save_uploaded_file_for_product(product: AoDaiProduct, file_storage) -> str:
    """Kiểm tra, lưu file upload vào static/images/aodai/ và cập nhật product.image_url."""
    filename = secure_filename(file_storage.filename or "")
    if not filename or not _is_allowed_filename(filename):
        raise ValueError("Chỉ hỗ trợ ảnh định dạng .jpg, .jpeg, .png, .webp, .gif hoặc .svg.")

    content = file_storage.read()
    if not content:
        raise ValueError("File ảnh bị rỗng.")
    if len(content) > MAX_UPLOAD_BYTES:
        raise ValueError("Dung lượng ảnh vượt quá giới hạn 2MB.")

    _ensure_upload_dir()
    ext = Path(filename).suffix.lower()
    safe_code = re.sub(r"[^A-Za-z0-9_-]+", "", (product.ma_sp or f"sp{product.id}")).lower()
    unique_name = f"{safe_code}_{uuid.uuid4().hex[:8]}{ext}"
    dest = UPLOAD_DIR / unique_name
    dest.write_bytes(content)

    old_url = product.image_url
    new_url = f"/static/images/aodai/{unique_name}"
    product.image_url = new_url
    db.session.commit()
    if old_url != new_url:
        _remove_local_image_if_managed(old_url)
    return new_url


def assign_image_from_source(product: AoDaiProduct, source: str) -> str:
    """Gán ảnh từ URL (http/https/static) hoặc copy từ đường dẫn file cục bộ trên máy."""
    clean = (source or "").strip()
    if not clean:
        raise ValueError("Vui lòng cung cấp đường dẫn URL hoặc đường dẫn file ảnh.")

    if _is_valid_image_url(clean):
        old_url = product.image_url
        product.image_url = clean
        db.session.commit()
        if old_url != clean:
            _remove_local_image_if_managed(old_url)
        return clean

    local_path = Path(clean)
    if not local_path.is_file():
        raise ValueError(
            "Đường dẫn ảnh không hợp lệ (hãy dùng URL bắt đầu bằng http://, https://, /static/ hoặc đường dẫn file có thật trên máy)."
        )
    if not _is_allowed_filename(local_path.name):
        raise ValueError("Chỉ hỗ trợ file ảnh .jpg, .jpeg, .png, .webp, .gif hoặc .svg.")
    if local_path.stat().st_size > MAX_UPLOAD_BYTES:
        raise ValueError("Dung lượng file ảnh vượt quá 2MB.")

    _ensure_upload_dir()
    safe_code = re.sub(r"[^A-Za-z0-9_-]+", "", (product.ma_sp or f"sp{product.id}")).lower()
    unique_name = f"{safe_code}_{uuid.uuid4().hex[:8]}{local_path.suffix.lower()}"
    shutil.copy2(local_path, UPLOAD_DIR / unique_name)

    old_url = product.image_url
    new_url = f"/static/images/aodai/{unique_name}"
    product.image_url = new_url
    db.session.commit()
    if old_url != new_url:
        _remove_local_image_if_managed(old_url)
    return new_url


def generate_aodai_svg_illustration(product: AoDaiProduct) -> str:
    """Sinh ảnh minh họa SVG mang phong cách truyền thống riêng cho từng bộ áo dài."""
    _ensure_upload_dir()
    primary = _safe_hex_color(product.mau_hex)
    darker = _darken_hex(primary, 0.42)
    mid = _darken_hex(primary, 0.72)

    ma_sp = html.escape(product.ma_sp or "")
    ten_sp = html.escape(product.ten_sp or "Áo Dài Di Sản")
    loai_sp = html.escape(product.loai_sp or "Áo dài truyền thống")
    chat_lieu = html.escape(product.chat_lieu or "Lụa tơ tằm")
    mau_sac = html.escape(product.mau_sac or "")
    kich_co = html.escape(product.kich_co or "M")

    # Tách tên sản phẩm tối đa 2 dòng để không tràn khung SVG
    words = ten_sp.split()
    line1, line2 = ten_sp, ""
    if len(ten_sp) > 26 and len(words) > 2:
        half = len(words) // 2
        line1 = " ".join(words[:half])
        line2 = " ".join(words[half:])

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 720" width="600" height="720">
  <defs>
    <linearGradient id="bg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{primary}"/>
      <stop offset="55%" stop-color="{mid}"/>
      <stop offset="100%" stop-color="{darker}"/>
    </linearGradient>
    <linearGradient id="gold" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#e5c88c"/>
      <stop offset="50%" stop-color="#c59b5f"/>
      <stop offset="100%" stop-color="#f3deb1"/>
    </linearGradient>
    <radialGradient id="glow" cx="50%" cy="38%" r="45%">
      <stop offset="0%" stop-color="#ffffff" stop-opacity="0.24"/>
      <stop offset="100%" stop-color="#ffffff" stop-opacity="0"/>
    </radialGradient>
  </defs>

  <rect width="600" height="720" fill="url(#bg)"/>
  <rect width="600" height="720" fill="url(#glow)"/>
  <rect x="20" y="20" width="560" height="680" rx="22" fill="none" stroke="url(#gold)" stroke-width="2" stroke-opacity="0.72"/>
  <rect x="30" y="30" width="540" height="660" rx="16" fill="none" stroke="#ffffff" stroke-width="1" stroke-opacity="0.2"/>

  <!-- Họa tiết vòng tròn hoa sen cách điệu phía sau -->
  <circle cx="300" cy="285" r="145" fill="none" stroke="url(#gold)" stroke-width="1.5" stroke-dasharray="6 6" stroke-opacity="0.55"/>
  <circle cx="300" cy="285" r="118" fill="#ffffff" fill-opacity="0.06"/>

  <!-- Hình bóng cách điệu tà Áo Dài Việt Nam -->
  <g transform="translate(300, 125)">
    <!-- Cổ áo đứng -->
    <path d="M-20,0 L20,0 L24,22 Q0,30 -24,22 Z" fill="#fff8ec" fill-opacity="0.92" stroke="url(#gold)" stroke-width="2"/>
    <!-- Vai & tay áo -->
    <path d="M-24,22 Q-76,34 -102,126 L-72,138 Q-54,84 -36,78 L-32,148 L32,148 L36,78 Q54,84 72,138 L102,126 Q76,34 24,22 Z"
          fill="#fff8ec" fill-opacity="0.92" stroke="url(#gold)" stroke-width="2"/>
    <!-- Tà áo trước thướt tha -->
    <path d="M-32,148 Q-48,255 -66,382 Q0,404 66,382 Q48,255 32,148 Z"
          fill="#fff8ec" fill-opacity="0.94" stroke="url(#gold)" stroke-width="2.2"/>
    <!-- Đường viền tà & hoa văn ngực -->
    <path d="M-20,24 Q10,48 26,104" fill="none" stroke="{primary}" stroke-width="3" stroke-linecap="round"/>
    <circle cx="0" cy="110" r="14" fill="{primary}" fill-opacity="0.18" stroke="url(#gold)" stroke-width="1.6"/>
    <circle cx="0" cy="110" r="5" fill="url(#gold)"/>
    <path d="M-24,352 Q0,368 24,352" fill="none" stroke="url(#gold)" stroke-width="2"/>
    <path d="M-38,368 Q0,386 38,368" fill="none" stroke="{primary}" stroke-width="1.8" stroke-opacity="0.45"/>
  </g>

  <!-- Huy hiệu mã sản phẩm -->
  <rect x="48" y="48" width="112" height="34" rx="17" fill="#000000" fill-opacity="0.34" stroke="url(#gold)" stroke-width="1"/>
  <text x="104" y="70" text-anchor="middle" fill="#fff6e5" font-family="Segoe UI, Arial, sans-serif" font-size="14" font-weight="700">{ma_sp}</text>

  <rect x="448" y="48" width="104" height="34" rx="17" fill="#000000" fill-opacity="0.34"/>
  <text x="500" y="70" text-anchor="middle" fill="#f3deb1" font-family="Segoe UI, Arial, sans-serif" font-size="13" font-weight="600">Size {kich_co}</text>

  <!-- Thông tin bộ áo dài -->
  <rect x="44" y="548" width="512" height="124" rx="16" fill="#1e0d0c" fill-opacity="0.56" stroke="url(#gold)" stroke-width="1" stroke-opacity="0.55"/>
  <text x="300" y="577" text-anchor="middle" fill="#f0d59c" font-family="Segoe UI, Arial, sans-serif" font-size="13" font-weight="700" letter-spacing="1.2">{loai_sp.upper()}</text>
  <text x="300" y="610" text-anchor="middle" fill="#ffffff" font-family="Georgia, serif" font-size="22" font-weight="700">{line1}</text>
  <text x="300" y="636" text-anchor="middle" fill="#ffffff" font-family="Georgia, serif" font-size="20" font-weight="700">{line2}</text>
  <text x="300" y="660" text-anchor="middle" fill="#ebd9bf" font-family="Segoe UI, Arial, sans-serif" font-size="13">{chat_lieu} • {mau_sac}</text>
</svg>
"""

    safe_code = re.sub(r"[^A-Za-z0-9_-]+", "", (product.ma_sp or f"sp{product.id}")).lower()
    filename = f"{safe_code}_illustration.svg"
    (UPLOAD_DIR / filename).write_text(svg, encoding="utf-8")

    old_url = product.image_url
    new_url = f"/static/images/aodai/{filename}"
    product.image_url = new_url
    db.session.commit()
    if old_url != new_url:
        _remove_local_image_if_managed(old_url)
    return new_url


# =========================================================
# REST APIs TRONG BLUEPRINT
# =========================================================

@ao_dai_image_bp.get("/api/products/images")
def api_list_product_images():
    products = AoDaiProduct.query.order_by(AoDaiProduct.id.asc()).all()
    items = [
        {
            "id": p.id,
            "ma_sp": p.ma_sp,
            "ten_sp": p.ten_sp,
            "loai_sp": p.loai_sp,
            "chat_lieu": p.chat_lieu,
            "kich_co": p.kich_co,
            "mau_sac": p.mau_sac,
            "mau_hex": p.mau_hex,
            "gia_ban": p.gia_ban,
            "image_url": p.image_url or "",
            "has_image": bool(p.image_url),
        }
        for p in products
    ]
    return jsonify({"success": True, "total": len(items), "products": items})


@ao_dai_image_bp.post("/api/products/<int:prod_id>/image")
def api_set_product_image(prod_id: int):
    product = db.session.get(AoDaiProduct, prod_id)
    if not product:
        return jsonify({"success": False, "message": "Không tìm thấy bộ áo dài."}), 404

    try:
        # 1. Upload file từ form multipart/form-data
        if "image" in request.files and request.files["image"].filename:
            new_url = save_uploaded_file_for_product(product, request.files["image"])
            return jsonify(
                {
                    "success": True,
                    "message": f"Đã tải ảnh minh họa cho {product.ma_sp} thành công!",
                    "image_url": new_url,
                    "product": product.to_dict(),
                }
            )

        # 2. Hoặc gán qua JSON / form field image_url
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            payload = request.form.to_dict()
        image_url = (payload.get("image_url") or "").strip()
        if not _is_valid_image_url(image_url):
            return jsonify(
                {
                    "success": False,
                    "message": "Vui lòng chọn file ảnh hoặc nhập URL hợp lệ (http://, https:// hoặc /static/...).",
                }
            ), 400

        new_url = assign_image_from_source(product, image_url)
        return jsonify(
            {
                "success": True,
                "message": f"Đã cập nhật link ảnh minh họa cho {product.ma_sp}!",
                "image_url": new_url,
                "product": product.to_dict(),
            }
        )
    except ValueError as exc:
        db.session.rollback()
        return jsonify({"success": False, "message": str(exc)}), 400
    except Exception:
        db.session.rollback()
        return jsonify({"success": False, "message": "Không thể lưu ảnh lúc này."}), 500


@ao_dai_image_bp.delete("/api/products/<int:prod_id>/image")
def api_delete_product_image(prod_id: int):
    product = db.session.get(AoDaiProduct, prod_id)
    if not product:
        return jsonify({"success": False, "message": "Không tìm thấy bộ áo dài."}), 404
    old_url = product.image_url
    product.image_url = None
    db.session.commit()
    _remove_local_image_if_managed(old_url)
    return jsonify(
        {
            "success": True,
            "message": f"Đã xóa ảnh minh họa của {product.ma_sp}.",
            "product": product.to_dict(),
        }
    )


@ao_dai_image_bp.post("/api/products/images/batch")
def api_batch_assign_images():
    """Gán hàng loạt ảnh theo danh sách [{"ma_sp": "AD001", "image_url": "..."}]."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or not isinstance(payload.get("items"), list):
        return jsonify({"success": False, "message": "Cần truyền mảng 'items'."}), 400

    updated = []
    errors = []
    for entry in payload["items"]:
        if not isinstance(entry, dict):
            continue
        ma_sp = str(entry.get("ma_sp") or "").strip().upper()
        url = str(entry.get("image_url") or "").strip()
        prod = AoDaiProduct.query.filter_by(ma_sp=ma_sp).first() if ma_sp else None
        if not prod:
            errors.append(f"Không tìm thấy mã '{ma_sp}'.")
            continue
        if not _is_valid_image_url(url):
            errors.append(f"URL ảnh của '{ma_sp}' không hợp lệ.")
            continue
        prod.image_url = url
        updated.append(ma_sp)

    db.session.commit()
    return jsonify(
        {
            "success": True,
            "updated_count": len(updated),
            "updated": updated,
            "errors": errors,
        }
    )


@ao_dai_image_bp.post("/api/products/images/generate-illustrations")
def api_generate_illustrations():
    """Tạo ảnh minh họa SVG đẹp cho tất cả bộ áo dài chưa có ảnh (hoặc ghi đè nếu overwrite=true)."""
    payload = request.get_json(silent=True)
    overwrite = bool(payload.get("overwrite")) if isinstance(payload, dict) else False

    products = AoDaiProduct.query.order_by(AoDaiProduct.id.asc()).all()
    generated = []
    for prod in products:
        if prod.image_url and not overwrite:
            continue
        url = generate_aodai_svg_illustration(prod)
        generated.append({"id": prod.id, "ma_sp": prod.ma_sp, "image_url": url})

    return jsonify(
        {
            "success": True,
            "generated_count": len(generated),
            "generated": generated,
            "message": f"Đã tạo ảnh minh họa cho {len(generated)} bộ áo dài!",
        }
    )


# =========================================================
# GIAO DIỆN WEB ĐỘC LẬP: /them-anh-ao-dai
# =========================================================

IMAGE_MANAGER_HTML = """<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Thêm Ảnh Minh Họa Áo Dài — Tiệm Áo Dài Di Sản</title>
  <style>
    :root {
      --crimson: #8b1e24;
      --crimson-dark: #631217;
      --gold: #c59b5f;
      --bg: #faf6f0;
      --surface: #ffffff;
      --text: #2a1e1c;
      --muted: #6f5d58;
      --border: #e8ddd0;
      --ok: #16794b;
      --err: #b42318;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      font-family: 'Segoe UI', system-ui, -apple-system, sans-serif;
      background: var(--bg);
      color: var(--text);
      min-height: 100vh;
    }
    header {
      background: linear-gradient(135deg, var(--crimson), var(--crimson-dark));
      color: #fff;
      padding: 16px 24px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
      flex-wrap: wrap;
      box-shadow: 0 6px 20px rgba(99, 18, 23, 0.25);
    }
    header h1 { font-size: 20px; }
    header p { font-size: 12px; color: #f5dfc0; margin-top: 2px; }
    .top-actions { display: flex; gap: 10px; flex-wrap: wrap; }
    .container { max-width: 1200px; margin: 24px auto; padding: 0 18px 50px; }
    .toolbar {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 14px 18px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
      flex-wrap: wrap;
      margin-bottom: 20px;
    }
    .grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
      gap: 20px;
    }
    .card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 16px;
      overflow: hidden;
      display: flex;
      flex-direction: column;
      box-shadow: 0 10px 24px rgba(42, 30, 28, 0.07);
    }
    .preview {
      height: 230px;
      position: relative;
      display: flex;
      align-items: center;
      justify-content: center;
      color: #fff;
      overflow: hidden;
    }
    .preview img {
      width: 100%;
      height: 100%;
      object-fit: cover;
      display: block;
    }
    .preview-empty {
      text-align: center;
      padding: 16px;
      font-size: 13px;
      opacity: 0.92;
    }
    .pill {
      position: absolute;
      top: 10px;
      left: 10px;
      background: rgba(0,0,0,0.52);
      color: #fff;
      padding: 4px 10px;
      border-radius: 999px;
      font-size: 11px;
      font-weight: 700;
    }
    .status-pill {
      position: absolute;
      top: 10px;
      right: 10px;
      padding: 4px 10px;
      border-radius: 999px;
      font-size: 11px;
      font-weight: 700;
    }
    .status-ok { background: #dcfce7; color: #166534; }
    .status-no { background: #fef3c7; color: #92400e; }
    .body { padding: 14px 16px 16px; display: flex; flex-direction: column; gap: 10px; flex: 1; }
    .title { font-weight: 700; font-size: 16px; }
    .meta { font-size: 12px; color: var(--muted); }
    .input-row { display: flex; gap: 6px; }
    .drop-zone {
        border: 2px dashed var(--gold);
        border-radius: 10px;
        padding: 14px;
        text-align: center;
        background: #fffdfb;
        color: var(--muted);
        font-size: 12px;
        cursor: pointer;
        transition: 0.2s;
    }

    .drop-zone.drag-over {
        background: #fff1dc;
        border-color: var(--crimson);
    }

    .drop-zone img {
        width: 100%;
        max-height: 150px;
        object-fit: contain;
        border-radius: 8px;
        margin-top: 8px;
    }

    .drop-zone input {
        display: none;
    }
    input[type="url"], input[type="file"] {
      width: 100%;
      font-size: 12px;
      padding: 8px 10px;
      border: 1px solid var(--border);
      border-radius: 8px;
      background: #fffdfb;
    }
    .btn {
      border: none;
      border-radius: 9px;
      padding: 8px 12px;
      font-size: 12px;
      font-weight: 600;
      cursor: pointer;
      text-decoration: none;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 5px;
    }
    .btn-primary { background: var(--crimson); color: #fff; }
    .btn-primary:hover { background: var(--crimson-dark); }
    .btn-gold { background: var(--gold); color: #2a1e1c; }
    .btn-outline { background: #fff; color: var(--text); border: 1px solid var(--border); }
    .btn-danger { background: #fee2e2; color: var(--err); }
    .actions { display: flex; gap: 8px; flex-wrap: wrap; }
    .toast {
      position: fixed;
      right: 18px;
      bottom: 18px;
      padding: 12px 16px;
      border-radius: 10px;
      color: #fff;
      font-size: 13px;
      font-weight: 600;
      display: none;
      z-index: 99;
      box-shadow: 0 10px 24px rgba(0,0,0,0.2);
    }
    .toast.show { display: block; }
    .toast.ok { background: var(--ok); }
    .toast.err { background: var(--err); }
  </style>
</head>
<body>
  <header>
    <div>
      <h1>🖼️ Thêm Ảnh Minh Họa Cho Từng Bộ Áo Dài</h1>
      <p>Upload ảnh từ máy tính, dán URL ảnh hoặc tạo ảnh minh họa SVG tự động — cập nhật trực tiếp lên Cửa hàng</p>
    </div>
    <div class="top-actions">
      <a class="btn btn-gold" href="/">🛍️ Xem trang Cửa hàng</a>
    </div>
  </header>

  <main class="container">
    <div class="toolbar">
      <div id="statsText" style="font-size:14px;font-weight:600;color:var(--crimson);">Đang tải danh sách áo dài...</div>
      <div class="actions">
        <button class="btn btn-primary" onclick="generateAll(false)">✨ Tạo ảnh minh họa cho bộ chưa có ảnh</button>
        <button class="btn btn-outline" onclick="loadList()">↻ Làm mới</button>
      </div>
    </div>
    <div id="grid" class="grid"></div>
  </main>

  <div id="toast" class="toast"></div>

  <script>
    function showToast(msg, isErr = false) {
      const el = document.getElementById("toast");
      el.textContent = msg;
      el.className = "toast show " + (isErr ? "err" : "ok");
      clearTimeout(el._t);
      el._t = setTimeout(() => { el.className = "toast"; }, 3200);
    }

    function esc(s) {
      const d = document.createElement("div");
      d.textContent = s == null ? "" : String(s);
      return d.innerHTML;
    }

    async function loadList() {
      const res = await fetch("/api/products/images");
      const data = await res.json();
      const items = data.products || [];
      const hasCount = items.filter(p => p.has_image).length;
      document.getElementById("statsText").textContent =
        `Tổng ${items.length} bộ áo dài • Đã có ảnh: ${hasCount}/${items.length}`;

      document.getElementById("grid").innerHTML = items.map(p => `
        <article class="card">
          <div class="preview" style="background:linear-gradient(135deg, ${esc(p.mau_hex || '#8b1e24')}, #2b1817);">
            <span class="pill">${esc(p.ma_sp)}</span>
            <span class="status-pill ${p.has_image ? 'status-ok' : 'status-no'}">
              ${p.has_image ? '✓ Đã có ảnh' : 'Chưa có ảnh'}
            </span>
            ${p.image_url
              ? `<img src="${esc(p.image_url)}?v=${Date.now()}" alt="${esc(p.ten_sp)}" onerror="this.style.display='none'" />`
              : `<div class="preview-empty">Chưa có ảnh minh họa<br/><small>Chọn ảnh từ máy hoặc dán URL bên dưới</small></div>`}
          </div>
          <div class="body">
            <div class="title">${esc(p.ten_sp)}</div>
            <div class="meta">${esc(p.loai_sp)} • ${esc(p.chat_lieu)} • Size ${esc(p.kich_co)} • ${esc(p.mau_sac)}</div>

            <div class="input-row">
              <input id="url-${p.id}" type="url" value="${esc(p.image_url)}" placeholder="Dán link ảnh https://..." />
              <button class="btn btn-primary" onclick="saveUrl(${p.id})">Lưu link</button>
            </div>

            <div class="drop-zone"
                id="drop-${p.id}"
                onclick="document.getElementById('file-${p.id}').click()"
                ondragover="event.preventDefault(); this.classList.add('drag-over')"
                ondragleave="this.classList.remove('drag-over')"
                ondrop="handleImageDrop(event, ${p.id})">

            <div id="drop-text-${p.id}">
                📁 Nhấn hoặc kéo thả ảnh vào đây
            </div>

            <img id="drop-preview-${p.id}" style="display:none;" />

            <input
                id="file-${p.id}"
                type="file"
                accept=".jpg,.jpeg,.png,.webp,.gif,.svg"
                onclick="event.stopPropagation()"
                onchange="previewSelectedImage(${p.id})"
            />
            </div>

            <div class="input-row">
            <button class="btn btn-gold"
                    style="width:100%;"
                    onclick="uploadFile(${p.id})">
                Tải ảnh lên
            </button>
            </div>

            ${p.has_image
              ? `<div class="actions"><button class="btn btn-danger" onclick="deleteImg(${p.id})">🗑️ Xóa ảnh</button></div>`
              : ""}
          </div>
        </article>
      `).join("");
    }

    async function saveUrl(id) {
      const url = document.getElementById("url-" + id).value.trim();
      const res = await fetch(`/api/products/${id}/image`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ image_url: url })
      });
      const data = await res.json();
      if (!res.ok) return showToast(data.message || "Lỗi cập nhật ảnh", true);
      showToast(data.message);
      loadList();
    }

    async function compressImage(file) {
    const maxBytes = 2 * 1024 * 1024;
    const targetBytes = 1.8 * 1024 * 1024;
    const allowedExt = /\\.(jpg|jpeg|png|webp|gif|svg)$/i;

    if (!allowedExt.test(file.name) || file.size === 0) {
     throw new Error("File ảnh không hợp lệ.");
    }

    if (file.size <= targetBytes) return file;

    const ext = file.name.split(".").pop().toLowerCase();

    if (["gif", "svg"].includes(ext)) {
        if (file.size <= maxBytes) return file;

        throw new Error("Ảnh GIF và SVG không được vượt quá 2MB.");
    }

    const url = URL.createObjectURL(file);

    try {
        const img = new Image();

        await new Promise((resolve, reject) => {
        img.onload = resolve;
        img.onerror = () => reject(new Error("Không thể đọc ảnh."));
        img.src = url;
        });

        const canvas = document.createElement("canvas");
        let scale = Math.min(1, 2400 / Math.max(img.width, img.height));
        let result = null;

        for (let i = 0; i < 8; i++) {
        canvas.width = Math.max(1, Math.round(img.width * scale));
        canvas.height = Math.max(1, Math.round(img.height * scale));

        const ctx = canvas.getContext("2d");
        ctx.drawImage(img, 0, 0, canvas.width, canvas.height);

        result = await new Promise(resolve =>
            canvas.toBlob(resolve, "image/webp", 0.9 - i * 0.06)
        );

        if (result && result.size <= targetBytes) break;

        scale *= 0.85;
        }

        if (!result || result.size > maxBytes) {
        throw new Error("Không thể nén ảnh xuống dưới 2MB.");
        }

        return new File(
        [result],
        file.name.replace(/\\.[^.]+$/, "") + ".webp",
        { type: "image/webp" }
        );
    } finally {
        URL.revokeObjectURL(url);
    }
    }

    function previewSelectedImage(id) {
    const input = document.getElementById("file-" + id);
    const file = input.files?.[0];

    if (!file) return;

    const preview = document.getElementById("drop-preview-" + id);
    const text = document.getElementById("drop-text-" + id);

    preview.src = URL.createObjectURL(file);
    preview.style.display = "block";
    text.textContent = `Đã chọn: ${file.name}`;
    }

    function handleImageDrop(event, id) {
    event.preventDefault();
    event.stopPropagation();

    const zone = document.getElementById("drop-" + id);
    zone.classList.remove("drag-over");

    const file = event.dataTransfer.files?.[0];
    if (!file) return;

    const input = document.getElementById("file-" + id);

    const transfer = new DataTransfer();
    transfer.items.add(file);
    input.files = transfer.files;

    previewSelectedImage(id);
    }

    async function uploadFile(id) {
        const input = document.getElementById("file-" + id);
        const file = input.files?.[0];

        if (!file) {
            return showToast("Vui lòng chọn ảnh trước!", true);
        }

        try {
            showToast("Đang tối ưu dung lượng ảnh...");

            const compressedFile = await compressImage(file);

            const fd = new FormData();
            fd.append("image", compressedFile);

            const res = await fetch(`/api/products/${id}/image`, {
                method: "POST",
                body: fd
            });

            const data = await res.json();

            if (!res.ok) {
                throw new Error(data.message || "Lỗi tải ảnh");
            }

            showToast(data.message || "Tải ảnh thành công!");
            loadList();

            } catch (err) {
                showToast(err.message || "Không thể tải ảnh.", true);
            }
        }

    async function deleteImg(id) {
      if (!confirm("Bạn muốn xóa ảnh minh họa của bộ áo dài này?")) return;
      const res = await fetch(`/api/products/${id}/image`, { method: "DELETE" });
      const data = await res.json();
      if (!res.ok) return showToast(data.message || "Lỗi xóa ảnh", true);
      showToast(data.message);
      loadList();
    }

    async function generateAll(overwrite) {
      const res = await fetch("/api/products/images/generate-illustrations", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ overwrite })
      });
      const data = await res.json();
      if (!res.ok) return showToast(data.message || "Lỗi tạo ảnh", true);
      showToast(data.message);
      loadList();
    }

    loadList();
  </script>
</body>
</html>
"""


@ao_dai_image_bp.get("/them-anh-ao-dai")
def page_image_manager():
    return render_template_string(IMAGE_MANAGER_HTML)


def register_image_routes(flask_app) -> None:
    """Đăng ký Blueprint thêm ảnh áo dài vào ứng dụng Flask (chỉ đăng ký 1 lần)."""
    if ao_dai_image_bp.name not in flask_app.blueprints:
        flask_app.register_blueprint(ao_dai_image_bp)


# =========================================================
# CLI CHẠY ĐỘC LẬP KHÔNG CẦN SỬA app.py
# =========================================================

def _run_cli() -> None:
    parser = argparse.ArgumentParser(
        description="Thêm và quản lý ảnh minh họa cho từng bộ Áo Dài."
    )
    parser.add_argument(
        "--seed",
        action="store_true",
        help="Tự động tạo và gắn ảnh minh họa SVG cho các bộ áo dài chưa có ảnh.",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Dùng kèm --seed để tạo lại ảnh cho cả các bộ đã có ảnh.",
    )
    parser.add_argument(
        "--set",
        nargs=2,
        metavar=("MA_SP", "URL_OR_FILE"),
        help="Gán ảnh minh họa cho 1 mã sản phẩm cụ thể (VD: --set AD001 https://...)",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="Liệt kê toàn bộ áo dài và đường dẫn ảnh hiện tại.",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("PORT", 5000)),
        help="Cổng chạy web server (mặc định 5000).",
    )
    args = parser.parse_args()

    import app as main_app

    register_image_routes(main_app.app)
    main_app.init_database()

    if args.seed:
        with main_app.app.app_context():
            products = AoDaiProduct.query.order_by(AoDaiProduct.id.asc()).all()
            count = 0
            for prod in products:
                if prod.image_url and not args.overwrite:
                    continue
                url = generate_aodai_svg_illustration(prod)
                print(f"[OK] {prod.ma_sp} - {prod.ten_sp} -> {url}")
                count += 1
            print(f"Hoàn tất! Đã tạo ảnh minh họa cho {count} bộ áo dài.")
        return

    if args.set:
        ma_sp, source = args.set[0].strip().upper(), args.set[1].strip()
        with main_app.app.app_context():
            prod = AoDaiProduct.query.filter_by(ma_sp=ma_sp).first()
            if not prod:
                print(f"[LỖI] Không tìm thấy bộ áo dài mã '{ma_sp}'.")
                raise SystemExit(1)
            url = assign_image_from_source(prod, source)
            print(f"[OK] Đã cập nhật ảnh cho {prod.ma_sp} ({prod.ten_sp}): {url}")
        return

    if args.list:
        with main_app.app.app_context():
            for prod in AoDaiProduct.query.order_by(AoDaiProduct.id.asc()).all():
                status = prod.image_url if prod.image_url else "(chưa có ảnh)"
                print(f"{prod.ma_sp:6s} | {prod.ten_sp:42s} | {status}")
        return

    print(f"Mở giao diện thêm ảnh tại: http://127.0.0.1:{args.port}/them-anh-ao-dai")
    print(f"Mở trang Cửa hàng tại:     http://127.0.0.1:{args.port}/")
    main_app.app.run(host="127.0.0.1", port=args.port, debug=False)


if __name__ == "__main__":
    _run_cli()
