import uuid

from flask import jsonify, redirect, render_template, request


def register_order_routes(
    app,
    db,
    Product,
    Order,
    OrderDetail,
    login_required,
    role_required,
    current_user
):
    """Đăng ký các route quản lý đơn hàng và bán hàng tại quầy (POS)."""

    # 0. TRANG QUAN LY DON HANG ADMIN
    @app.route("/admin/orders-page", methods=["GET"])
    def admin_orders_page():
        if not current_user.is_authenticated:
            return redirect("/login-page")
        if current_user.role not in ("admin", "manager", "employee"):
            return jsonify({
                "success": False,
                "message": "Bạn không có quyền truy cập trang quản lý đơn hàng."
            }), 403
        return render_template("admin_orders.html", user=current_user)

    # 1. LAY DANH SACH SAN PHAM CHO POS
    @app.route("/orders/products", methods=["GET"])
    @login_required
    def get_order_products():
        products = (
            Product.query
            .filter(Product.quantity > 0)
            .order_by(Product.name.asc())
            .all()
        )
        return jsonify({
            "success": True,
            "products": [product.to_dict() for product in products]
        })

    # 2. TAO DON HANG BAN TAI QUAY (POS - NHIEU SAN PHAM)
    @app.route("/orders/pos", methods=["POST"])
    @role_required("admin", "manager", "employee")
    def create_pos_order():
        data = request.get_json(silent=True) or {}

        customer_name = (data.get("customer_name") or "Khách lẻ").strip() or "Khách lẻ"
        customer_phone = (data.get("customer_phone") or "").strip() or None
        shipping_address = (data.get("shipping_address") or "Mua tại quầy").strip() or "Mua tại quầy"
        payment_method = (data.get("payment_method") or "Tiền mặt").strip() or "Tiền mặt"
        note = (data.get("note") or "").strip() or None
        items = data.get("items")

        if not isinstance(items, list) or not items:
            return jsonify({
                "success": False,
                "message": "Vui lòng chọn ít nhất một sản phẩm."
            }), 400

        try:
            discount = float(data.get("discount", 0) or 0)
        except (TypeError, ValueError):
            return jsonify({
                "success": False,
                "message": "Giảm giá không hợp lệ."
            }), 400

        if discount < 0:
            return jsonify({
                "success": False,
                "message": "Giảm giá không được âm."
            }), 400

        seen_product_ids = set()
        prepared_items = []
        gross_total = 0.0

        for item in items:
            if not isinstance(item, dict):
                return jsonify({
                    "success": False,
                    "message": "Dữ liệu sản phẩm không hợp lệ."
                }), 400

            product_id = item.get("product_id")
            quantity = item.get("quantity")

            if (
                isinstance(product_id, bool)
                or not isinstance(product_id, int)
                or isinstance(quantity, bool)
                or not isinstance(quantity, int)
                or quantity <= 0
            ):
                return jsonify({
                    "success": False,
                    "message": "Mã sản phẩm và số lượng phải là số nguyên dương."
                }), 400

            if product_id in seen_product_ids:
                return jsonify({
                    "success": False,
                    "message": "Sản phẩm bị trùng trong đơn hàng."
                }), 400

            seen_product_ids.add(product_id)

            product = db.session.get(Product, product_id)
            if product is None:
                return jsonify({
                    "success": False,
                    "message": f"Không tìm thấy sản phẩm ID {product_id}."
                }), 404

            if product.quantity < quantity:
                return jsonify({
                    "success": False,
                    "message": f"Sản phẩm '{product.name}' chỉ còn {product.quantity} trong kho.",
                    "product_id": product.id
                }), 400

            unit_price = float(product.price)
            subtotal = unit_price * quantity
            gross_total += subtotal

            prepared_items.append((product, quantity, unit_price, subtotal))

        if discount > gross_total:
            return jsonify({
                "success": False,
                "message": "Giảm giá không được lớn hơn tổng tiền hàng."
            }), 400

        total_amount = gross_total - discount
        order_code = "DH" + uuid.uuid4().hex[:8].upper()

        try:
            order = Order(
                order_code=order_code,
                customer_name=customer_name,
                customer_phone=customer_phone,
                shipping_address=shipping_address,
                employee_id=current_user.id,
                total_amount=total_amount,
                discount=discount,
                payment_method=payment_method,
                status="Hoàn thành",
                channel="POS",
                note=note
            )
            db.session.add(order)
            db.session.flush()

            created_details = []
            for product, quantity, unit_price, subtotal in prepared_items:
                product.quantity -= quantity
                detail = OrderDetail(
                    order_id=order.id,
                    product_id=product.id,
                    product_name=product.name,
                    quantity=quantity,
                    unit_price=unit_price,
                    discount=0,
                    subtotal=subtotal
                )
                db.session.add(detail)
                created_details.append(detail)

            db.session.commit()

            return jsonify({
                "success": True,
                "message": "Tạo đơn hàng tại quầy thành công.",
                "order": order.to_dict(),
                "details": [detail.to_dict() for detail in created_details]
            }), 201

        except Exception as exc:
            db.session.rollback()
            return jsonify({
                "success": False,
                "message": "Không thể tạo đơn hàng.",
                "error": str(exc)
            }), 500

    # 3. ADMIN XEM & TIM KIEM DANH SACH DON HANG (MA DON / TEN / SDT)
    @app.route("/admin/orders", methods=["GET"])
    @role_required("admin", "manager", "employee")
    def get_orders():
        keyword = request.args.get("keyword", "").strip()
        status = request.args.get("status", "").strip()

        query = Order.query

        if keyword:
            kw = f"%{keyword}%"
            query = query.filter(
                db.or_(
                    Order.order_code.ilike(kw),
                    Order.customer_name.ilike(kw),
                    Order.customer_phone.ilike(kw)
                )
            )

        if status:
            query = query.filter(Order.status == status)

        orders = query.order_by(Order.created_at.desc(), Order.id.desc()).all()

        return jsonify({
            "success": True,
            "total": len(orders),
            "orders": [order.to_dict() for order in orders]
        })

    # 4. ADMIN XEM CHI TIET DON HANG (HO TRO ID HOAC MA DON HANG)
    @app.route("/admin/orders/<order_identifier>", methods=["GET"])
    @role_required("admin", "manager", "employee")
    def get_order_detail(order_identifier):
        if order_identifier.isdigit():
            order = db.session.get(Order, int(order_identifier))
        else:
            order = Order.query.filter_by(order_code=order_identifier).first()

        if order is None:
            return jsonify({
                "success": False,
                "message": "Không tìm thấy đơn hàng."
            }), 404

        return jsonify({
            "success": True,
            "order": order.to_dict(),
            "details": [detail.to_dict() for detail in order.order_details]
        })
