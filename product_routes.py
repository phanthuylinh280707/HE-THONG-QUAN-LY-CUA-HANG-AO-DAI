
from flask import jsonify


def register_product_routes(app, db, Product, permission_required, get_request_data):

    # 1. CAP NHAT SAN PHAM AO DAI
    @app.route("/products/<int:product_id>", methods=["PUT"])
    @permission_required("manage_products")
    def update_product(product_id):

        product = db.session.get(Product, product_id)

        if product is None:
            return jsonify({
                "success": False,
                "message": "Không tìm thấy sản phẩm."
            }), 404

        data = get_request_data()

        # Cap nhat ten san pham
        if "name" in data:
            if not isinstance(data["name"], str) or not data["name"].strip():
                return jsonify({
                    "success": False,
                    "message": "Tên sản phẩm không hợp lệ."
                }), 400

            product.name = data["name"].strip()

        # Cap nhat gia san pham
        if "price" in data:
            try:
                price = float(data["price"])
            except (ValueError, TypeError):
                return jsonify({
                    "success": False,
                    "message": "Giá sản phẩm phải là số."
                }), 400

            if price < 0:
                return jsonify({
                    "success": False,
                    "message": "Giá sản phẩm không được âm."
                }), 400

            product.price = price

        # Cap nhat so luong
        if "quantity" in data:
            quantity = data["quantity"]

            if (
                isinstance(quantity, bool)
                or not isinstance(quantity, int)
                or quantity < 0
            ):
                return jsonify({
                    "success": False,
                    "message": "Số lượng phải là số nguyên không âm."
                }), 400

            product.quantity = quantity

        # Cap nhat mo ta
        if "description" in data:
            description = data["description"]

            if description is not None and not isinstance(description, str):
                return jsonify({
                    "success": False,
                    "message": "Mô tả sản phẩm không hợp lệ."
                }), 400

            product.description = description

        try:
            db.session.commit()

            return jsonify({
                "success": True,
                "message": "Cập nhật sản phẩm áo dài thành công.",
                "product": product.to_dict()
            })

        except Exception:
            db.session.rollback()

            return jsonify({
                "success": False,
                "message": "Không thể cập nhật sản phẩm."
            }), 500

    # 2. XOA SAN PHAM AO DAI
    @app.route("/products/<int:product_id>", methods=["DELETE"])
    @permission_required("manage_products")
    def delete_product(product_id):

        product = db.session.get(Product, product_id)

        if product is None:
            return jsonify({
                "success": False,
                "message": "Không tìm thấy sản phẩm cần xóa."
            }), 404

        try:
            db.session.delete(product)
            db.session.commit()

            return jsonify({
                "success": True,
                "message": "Xóa sản phẩm áo dài thành công.",
                "deleted_product_id": product_id
            })

        except Exception:
            db.session.rollback()

            return jsonify({
                "success": False,
                "message": "Không thể xóa sản phẩm."
            }), 500
