import os
import csv
from datetime import datetime
ALLOWED_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp'}

def is_valid_image_extension(filename):
    ext = os.path.splitext(filename)[1].lower()
    return ext in ALLOWED_EXTENSIONS
MAX_IMAGE_SIZE_MB = 5

def is_valid_image_size(file_size_bytes):
    return file_size_bytes <= MAX_IMAGE_SIZE_MB * 1024 * 1024
def generate_unique_image_name(product_id, original_filename):
    ext = os.path.splitext(original_filename)[1].lower()
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return f"aodai_{product_id}_{timestamp}{ext}"
DEFAULT_IMAGE_PATH = "/static/images/default-aodai.png"

def get_product_image_url(image_path):
    if not image_path or not str(image_path).strip():
        return DEFAULT_IMAGE_PATH
    return image_path
def build_image_preview_meta(filename, file_size_bytes):
    return {
        "filename": filename,
        "size_kb": round(file_size_bytes / 1024, 2),
        "is_valid": is_valid_image_extension(filename) and is_valid_image_size(file_size_bytes)
    }
def validate_import_entry(quantity, unit_price):
    if quantity <= 0:
        return False, "Số lượng nhập phải lớn hơn 0"
    if unit_price < 0:
        return False, "Đơn giá nhập không được âm"
    return True, "Hợp lệ"
def calculate_import_total(items):
    return sum(item.get("quantity", 0) * item.get("unit_price", 0) for item in items)
def get_stock_status(current_stock, threshold=5):
    if current_stock <= 0:
        return "Hết hàng"
    if current_stock < threshold:
        return "Sắp hết hàng"
    return "Còn hàng"
def filter_import_history(records, keyword="", target_date=""):
    result = []
    for r in records:
        match_kw = keyword.lower() in r.get("product_name", "").lower() if keyword else True
        match_date = r.get("date", "") == target_date if target_date else True
        if match_kw and match_date:
            result.append(r)
    return result
def export_imports_to_csv(records, filepath="import_history.csv"):
    if not records:
        return False
    keys = records[0].keys()
    with open(filepath, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=keys)
        writer.writeheader()
        writer.writerows(records)
    return True
def format_vnd(amount):
    return f"{int(amount):,}".replace(",", ".") + " đ"
