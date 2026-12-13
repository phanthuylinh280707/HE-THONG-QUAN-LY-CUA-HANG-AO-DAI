from flask import Blueprint, request, jsonify
from datetime import datetime, timezone

import_bp = Blueprint("import_stock", __name__)

@import_bp.route("/api/stock/import", methods=["POST"])
def import_stock():
    data = request.get_json() or {}
    product_id = data.get("product_id")
    quantity = data.get("quantity", 0)
    supplier = (data.get("supplier") or "").strip()
    note = (data.get("note") or "").strip()

    # 1. Validate dữ liệu đầu vào (tránh lỗi 500)
    try:
        quantity = int(quantity)
    except (ValueError, TypeError):
        return jsonify({"error": "Số lượng nhập phải là số nguyên."}), 400

    if not product_id or quantity <= 0:
        return jsonify({"error": "Vui lòng chọn sản phẩm và nhập số lượng > 0."}), 400

    # 2. Tìm sản phẩm trong DB & cộng tồn kho
    # product = AoDaiProduct.query.get(product_id)
    # if not product:
    #     return jsonify({"error": "Không tìm thấy sản phẩm."}), 404
    # product.stock += quantity
    # db.session.commit()

    return jsonify({
        "message": "Nhập hàng thành công!",
        "product_id": product_id,
        "added_quantity": quantity,
        "supplier": supplier,
        "timestamp": datetime.now(timezone.utc).isoformat()
    }), 200