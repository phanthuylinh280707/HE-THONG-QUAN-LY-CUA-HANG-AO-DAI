
import os
from functools import wraps

import click
from flask import Flask, request, jsonify, render_template, redirect
from flask_sqlalchemy import SQLAlchemy
from flask_login import (
    LoginManager,
    UserMixin,
    login_user,
    login_required,
    logout_user,
    current_user
)
from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)
from datetime import datetime

# 1. KHOI TAO UNG DUNG

app = Flask(__name__)

app.config["SECRET_KEY"] = os.environ.get(
    "SECRET_KEY",
    "development-secret-key-change-this"
)

app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///ao_dai.db"

app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

db = SQLAlchemy(app)

login_manager = LoginManager()
login_manager.init_app(app)


# 2. KHAI BAO VAI TRO VA QUYEN HAN

ROLES = ["admin", "manager", "employee"]

ROLE_PERMISSIONS = {
    "admin": [
        "manage_accounts",
        "manage_products",
        "manage_inventory",
        "manage_customers",
        "manage_orders",
        "view_reports"
    ],

    "manager": [
        "manage_products",
        "manage_inventory",
        "manage_customers",
        "manage_orders",
        "view_reports"
    ],

    "employee": [
        "view_products",
        "manage_orders",
        "view_customers"
    ]
}

ROLE_NAMES = {
    "admin": "Quản trị viên",
    "manager": "Quản lý",
    "employee": "Nhân viên"
}


# 3. XAY DUNG BANG TAI KHOAN NGUOI DUNG

class User(UserMixin, db.Model):

    __tablename__ = "users"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    username = db.Column(
        db.String(50),
        unique=True,
        nullable=False
    )

    password = db.Column(
        db.String(255),
        nullable=False
    )

    full_name = db.Column(
        db.String(100),
        nullable=False
    )

    role = db.Column(
        db.String(20),
        nullable=False,
        default="employee"
    )

    is_active_account = db.Column(
        db.Boolean,
        nullable=False,
        default=True
    )

    def set_password(self, password):
        self.password = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password, password)

    @property
    def is_active(self):
        return self.is_active_account

    def has_permission(self, permission):
        return permission in ROLE_PERMISSIONS.get(
            self.role, []
        )

    def to_dict(self):

        return {
            "id": self.id,
            "username": self.username,
            "full_name": self.full_name,
            "role": self.role,
            "role_name": ROLE_NAMES.get(self.role),
            "is_active": self.is_active_account
        }

# 3.1. XAY DUNG BANG SAN PHAM AO DAI

class Product(db.Model):

    __tablename__ = "products"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    name = db.Column(
        db.String(150),
        nullable=False
    )

    price = db.Column(
        db.Float,
        nullable=False
    )

    quantity = db.Column(
        db.Integer,
        nullable=False,
        default=0
    )

    description = db.Column(
        db.Text,
        nullable=True
    )

    def to_dict(self):

        return {
            "id": self.id,
            "name": self.name,
            "price": self.price,
            "quantity": self.quantity,
            "description": self.description
        }
# 3.2. XAY DUNG BANG DON HANG

class Order(db.Model):

    __tablename__ = "orders"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    order_code = db.Column(
        db.String(30),
        unique=True,
        nullable=False
    )

    customer_name = db.Column(
        db.String(100),
        nullable=True
    )

    customer_phone = db.Column(
        db.String(15),
        nullable=True
    )

    shipping_address = db.Column(
        db.String(255),
        nullable=True
    )

    employee_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=True
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        nullable=False
    )

    total_amount = db.Column(
        db.Float,
        nullable=False,
        default=0
    )

    discount = db.Column(
        db.Float,
        nullable=False,
        default=0
    )

    payment_method = db.Column(
        db.String(50),
        nullable=True
    )

    status = db.Column(
        db.String(50),
        nullable=False,
        default="Chờ xác nhận"
    )

    note = db.Column(
        db.Text,
        nullable=True
    )
    channel = db.Column(
        db.String(20),
        nullable=False,
        default="POS"
    )

    def to_dict(self):
        return {
            "id": self.id,
            "order_code": self.order_code,
            "customer_name": self.customer_name,
            "customer_phone": self.customer_phone,
            "shipping_address": self.shipping_address,
            "employee_id": self.employee_id,
            "created_at": self.created_at.strftime("%Y-%m-%d %H:%M:%S") if self.created_at else None,
            "total_amount": float(self.total_amount or 0),
            "discount": float(self.discount or 0),
            "payment_method": self.payment_method,
            "status": self.status,
            "channel": self.channel,
            "note": self.note
        }
    order_details = db.relationship(
        "OrderDetail",
        backref="order",
        cascade="all, delete-orphan"
    )
# 3.3. XAY DUNG BANG CHI TIET DON HANG

class OrderDetail(db.Model):

    __tablename__ = "order_details"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    order_id = db.Column(
        db.Integer,
        db.ForeignKey("orders.id"),
        nullable=False
    )

    product_id = db.Column(
        db.Integer,
        db.ForeignKey("products.id"),
        nullable=False
    )

    product_name = db.Column(
        db.String(150),
        nullable=False
    )

    quantity = db.Column(
        db.Integer,
        nullable=False
    )

    unit_price = db.Column(
        db.Float,
        nullable=False
    )

    discount = db.Column(
        db.Float,
        default=0
    )

    subtotal = db.Column(
        db.Float,
        nullable=False
    )
    def to_dict(self):
        return {
            "id": self.id,
            "order_id": self.order_id,
            "product_id": self.product_id,
            "product_name": self.product_name,
            "quantity": self.quantity,
            "unit_price": float(self.unit_price or 0),
            "discount": float(self.discount or 0),
            "subtotal": float(self.subtotal or 0)
        }
# 4. LOAD THONG TIN NGUOI DUNG


@login_manager.user_loader
def load_user(user_id):

    try:
        return db.session.get(User, int(user_id))
    except (ValueError, TypeError):
        return None


@login_manager.unauthorized_handler
def unauthorized():

    return jsonify({
        "success": False,
        "message": "Vui lòng đăng nhập để sử dụng chức năng này."
    }), 401


# 5. HAM KIEM TRA QUYEN

def role_required(*allowed_roles):

    def decorator(func):

        @wraps(func)
        @login_required
        def wrapper(*args, **kwargs):

            if current_user.role not in allowed_roles:

                return jsonify({
                    "success": False,
                    "message": "Bạn không có quyền thực hiện chức năng này."
                }), 403

            return func(*args, **kwargs)

        return wrapper

    return decorator


def permission_required(permission):

    def decorator(func):

        @wraps(func)
        @login_required
        def wrapper(*args, **kwargs):

            if not current_user.has_permission(permission):

                return jsonify({
                    "success": False,
                    "message": "Bạn không có quyền thực hiện thao tác này."
                }), 403

            return func(*args, **kwargs)

        return wrapper

    return decorator


# 6. HAM KIEM TRA DU LIEU

def get_request_data():

    return request.get_json(silent=True) or {}


def find_user(user_id):

    user = db.session.get(User, user_id)

    if user is None:
        return None

    return user


def count_active_admins():

    return User.query.filter_by(
        role="admin",
        is_active_account=True
    ).count()


# 7. TRANG CHU KIEM TRA HE THONG

@app.route("/", methods=["GET"])
def home():

    return jsonify({
        "success": True,
        "message": "Hệ thống quản lý cửa hàng áo dài đang hoạt động.",
        "version": "1.0",
        "module": "Quản lý tài khoản và phân quyền"
    })


# 8. DANG NHAP

@app.route("/login-page", methods=["GET"])
def login_page():
    if current_user.is_authenticated:
        return redirect("/admin/orders-page")
    return render_template("login.html")


@app.route("/login", methods=["POST"])
def login():

    data = get_request_data()

    username = data.get("username", "").strip()
    password = data.get("password", "")

    if not username or not password:

        return jsonify({
            "success": False,
            "message": "Vui lòng nhập tên đăng nhập và mật khẩu."
        }), 400

    user = User.query.filter_by(
        username=username
    ).first()

    if user is None or not user.check_password(password):

        return jsonify({
            "success": False,
            "message": "Tên đăng nhập hoặc mật khẩu không chính xác."
        }), 401

    if not user.is_active_account:

        return jsonify({
            "success": False,
            "message": "Tài khoản đã bị khóa."
        }), 403

    login_user(user)

    return jsonify({
        "success": True,
        "message": "Đăng nhập thành công.",
        "user": user.to_dict()
    })


# 9. DANG XUAT

@app.route("/logout", methods=["POST"])
@login_required
def logout():

    logout_user()

    return jsonify({
        "success": True,
        "message": "Đăng xuất thành công."
    })


# 10. XEM THONG TIN TAI KHOAN DANG DANG NHAP

@app.route("/profile", methods=["GET"])
@login_required
def profile():

    return jsonify({
        "success": True,
        "user": current_user.to_dict()
    })


# 11. TRANG QUAN TRI

@app.route("/admin", methods=["GET"])
@role_required("admin")
def admin_dashboard():

    return jsonify({
        "success": True,
        "message": "Chào mừng quản trị viên.",
        "total_users": User.query.count()
    })



# 12. ADMIN XEM DANH SACH TAI KHOAN

@app.route("/admin/users", methods=["GET"])
@role_required("admin")
def get_users():

    users = User.query.order_by(User.id.asc()).all()

    return jsonify({
        "success": True,
        "message": "Lấy danh sách tài khoản thành công.",
        "users": [user.to_dict() for user in users]
    })


# 13. ADMIN TAO TAI KHOAN NHAN VIEN

@app.route("/admin/users", methods=["POST"])
@role_required("admin")
def create_user():

    data = get_request_data()

    username = data.get("username", "").strip()
    password = data.get("password", "")
    full_name = data.get("full_name", "").strip()
    role = data.get("role", "employee")

    if not username or not password or not full_name:

        return jsonify({
            "success": False,
            "message": "Vui lòng nhập đầy đủ thông tin."
        }), 400

    if len(password) < 8:

        return jsonify({
            "success": False,
            "message": "Mật khẩu phải có ít nhất 8 ký tự."
        }), 400

    if role not in ROLES:

        return jsonify({
            "success": False,
            "message": "Vai trò không hợp lệ."
        }), 400

    existing_user = User.query.filter_by(
        username=username
    ).first()

    if existing_user:

        return jsonify({
            "success": False,
            "message": "Tên đăng nhập đã tồn tại."
        }), 409

    new_user = User(
        username=username,
        full_name=full_name,
        role=role,
        is_active_account=True
    )

    new_user.set_password(password)

    try:

        db.session.add(new_user)
        db.session.commit()

        return jsonify({
            "success": True,
            "message": "Tạo tài khoản thành công.",
            "user": new_user.to_dict()
        }), 201

    except Exception:

        db.session.rollback()

        return jsonify({
            "success": False,
            "message": "Không thể tạo tài khoản."
        }), 500


# 14. ADMIN CHINH SUA THONG TIN NHAN VIEN

@app.route("/admin/users/<int:user_id>", methods=["PUT"])
@role_required("admin")
def update_user(user_id):

    user = find_user(user_id)

    if user is None:

        return jsonify({
            "success": False,
            "message": "Không tìm thấy tài khoản."
        }), 404

    data = get_request_data()

    full_name = data.get("full_name")

    if full_name is not None:

        if not isinstance(full_name, str) or not full_name.strip():

            return jsonify({
                "success": False,
                "message": "Họ tên không hợp lệ."
            }), 400

        user.full_name = full_name.strip()

    try:

        db.session.commit()

        return jsonify({
            "success": True,
            "message": "Cập nhật thông tin thành công.",
            "user": user.to_dict()
        })

    except Exception:

        db.session.rollback()

        return jsonify({
            "success": False,
            "message": "Không thể cập nhật thông tin."
        }), 500


# 15. ADMIN THAY DOI VAI TRO TAI KHOAN

@app.route("/admin/users/<int:user_id>/role", methods=["PUT"])
@role_required("admin")
def update_user_role(user_id):

    user = find_user(user_id)

    if user is None:

        return jsonify({
            "success": False,
            "message": "Không tìm thấy tài khoản."
        }), 404

    data = get_request_data()

    new_role = data.get("role")

    if new_role not in ROLES:

        return jsonify({
            "success": False,
            "message": "Vai trò không hợp lệ."
        }), 400

    # Khong cho phep Admin tu ha quyen cua minh
    if user.id == current_user.id and new_role != "admin":

        return jsonify({
            "success": False,
            "message": "Không thể tự thay đổi vai trò Admin của mình."
        }), 400

    # Khong cho phep ha quyen Admin cuoi cung
    if (
        user.role == "admin"
        and new_role != "admin"
        and user.is_active_account
        and count_active_admins() <= 1
    ):

        return jsonify({
            "success": False,
            "message": "Hệ thống phải có ít nhất một Admin hoạt động."
        }), 400

    user.role = new_role

    try:

        db.session.commit()

        return jsonify({
            "success": True,
            "message": "Thay đổi vai trò thành công.",
            "user": user.to_dict()
        })

    except Exception:

        db.session.rollback()

        return jsonify({
            "success": False,
            "message": "Không thể thay đổi vai trò."
        }), 500


# 16. ADMIN KHOA HOAC MO KHOA TAI KHOAN

@app.route("/admin/users/<int:user_id>/status", methods=["PUT"])
@role_required("admin")
def update_user_status(user_id):

    user = find_user(user_id)

    if user is None:

        return jsonify({
            "success": False,
            "message": "Không tìm thấy tài khoản."
        }), 404

    data = get_request_data()

    if "active" not in data or not isinstance(data["active"], bool):

        return jsonify({
            "success": False,
            "message": "Trạng thái phải là true hoặc false."
        }), 400

    new_status = data["active"]

    # Khong cho phep tu khoa tai khoan cua minh
    if user.id == current_user.id and new_status is False:

        return jsonify({
            "success": False,
            "message": "Không thể tự khóa tài khoản đang đăng nhập."
        }), 400

    # Khong cho phep khoa Admin cuoi cung
    if (
        user.role == "admin"
        and user.is_active_account
        and new_status is False
        and count_active_admins() <= 1
    ):

        return jsonify({
            "success": False,
            "message": "Không thể khóa Admin hoạt động cuối cùng."
        }), 400

    user.is_active_account = new_status

    try:

        db.session.commit()

        return jsonify({
            "success": True,
            "message": (
                "Mở khóa tài khoản thành công."
                if new_status
                else "Khóa tài khoản thành công."
            ),
            "user": user.to_dict()
        })

    except Exception:

        db.session.rollback()

        return jsonify({
            "success": False,
            "message": "Không thể cập nhật trạng thái tài khoản."
        }), 500


# 17. ADMIN XOA TAI KHOAN


@app.route("/admin/users/<int:user_id>", methods=["DELETE"])
@role_required("admin")
def delete_user(user_id):

    user = find_user(user_id)

    if user is None:

        return jsonify({
            "success": False,
            "message": "Không tìm thấy tài khoản."
        }), 404

    if user.id == current_user.id:

        return jsonify({
            "success": False,
            "message": "Không thể tự xóa tài khoản đang đăng nhập."
        }), 400

    if (
        user.role == "admin"
        and user.is_active_account
        and count_active_admins() <= 1
    ):

        return jsonify({
            "success": False,
            "message": "Không thể xóa Admin hoạt động cuối cùng."
        }), 400

    try:

        db.session.delete(user)
        db.session.commit()

        return jsonify({
            "success": True,
            "message": "Xóa tài khoản thành công."
        })

    except Exception:

        db.session.rollback()

        return jsonify({
            "success": False,
            "message": "Không thể xóa tài khoản."
        }), 500



# 18. XEM DANH SACH QUYEN THEO VAI TRO

@app.route("/admin/permissions", methods=["GET"])
@role_required("admin")
def get_permissions():

    return jsonify({
        "success": True,
        "permissions": {
            role: {
                "role_name": ROLE_NAMES[role],
                "permissions": ROLE_PERMISSIONS[role]
            }
            for role in ROLES
        }
    })


# 19. KIEM TRA QUYEN CUA NGUOI DUNG

@app.route("/check-permission/<string:permission>", methods=["GET"])
@login_required
def check_user_permission(permission):

    allowed = current_user.has_permission(permission)

    return jsonify({
        "success": True,
        "username": current_user.username,
        "role": current_user.role,
        "permission": permission,
        "allowed": allowed,
        "message": (
            "Bạn được phép thực hiện chức năng này."
            if allowed
            else "Bạn không có quyền thực hiện chức năng này."
        )
    })


# 20. CHUC NANG QUAN LY SAN PHAM (VI DU PHAN QUYEN)

@app.route("/manage-products", methods=["GET"])
@permission_required("manage_products")
def manage_products():

    return jsonify({
        "success": True,
        "message": "Bạn được phép quản lý sản phẩm áo dài."
    })


@app.route("/view-products", methods=["GET"])
@login_required
def view_products():

    if not (
        current_user.has_permission("view_products")
        or current_user.has_permission("manage_products")
    ):

        return jsonify({
            "success": False,
            "message": "Bạn không có quyền xem sản phẩm."
        }), 403

    return jsonify({
        "success": True,
        "message": "Bạn được phép xem danh sách sản phẩm."
    })

# 20.1. LAY DANH SACH SAN PHAM AO DAI

@app.route("/products", methods=["GET"])
@login_required
def get_products():

    if not (
        current_user.has_permission("view_products")
        or current_user.has_permission("manage_products")
    ):

        return jsonify({
            "success": False,
            "message": "Bạn không có quyền xem sản phẩm."
        }), 403

    products = Product.query.order_by(
        Product.id.asc()
    ).all()

    return jsonify({
        "success": True,
        "message": "Lấy danh sách sản phẩm thành công.",
        "products": [
            product.to_dict()
            for product in products
        ]
    })

# 21. TAO CO SO DU LIEU

@app.cli.command("init-db")
def init_db():

    db.create_all()

    click.echo("Đã khởi tạo cơ sở dữ liệu thành công!")


# 22. TAO TAI KHOAN ADMIN DAU TIEN


@app.cli.command("create-admin")
def create_admin():

    db.create_all()

    username = click.prompt("Tên đăng nhập")
    full_name = click.prompt("Họ và tên")
    password = click.prompt(
        "Mật khẩu",
        hide_input=True,
        confirmation_prompt=True
    )

    if not username.strip() or not full_name.strip():

        click.echo("Tên đăng nhập và họ tên không được để trống.")
        return

    if len(password) < 8:

        click.echo("Mật khẩu phải có ít nhất 8 ký tự.")
        return

    existing_user = User.query.filter_by(
        username=username.strip()
    ).first()

    if existing_user:

        click.echo("Tên đăng nhập đã tồn tại!")
        return

    admin = User(
        username=username.strip(),
        full_name=full_name.strip(),
        role="admin",
        is_active_account=True
    )

    admin.set_password(password)

    try:

        db.session.add(admin)
        db.session.commit()

        click.echo("Tạo tài khoản Admin thành công!")

    except Exception:

        db.session.rollback()

        click.echo("Không thể tạo tài khoản Admin.")

# ĐĂNG KÝ CÁC CHỨC NĂNG QUẢN LÝ SẢN PHẨM
from product_routes import register_product_routes

register_product_routes(
    app,
    db,
    Product,
    permission_required,
    get_request_data
)
# QUAN LY DON HANG VA TRA CUU VAN DON
from order_routes import register_order_routes

register_order_routes(
    app,
    db,
    Product,
    Order,
    OrderDetail,
    login_required,
    role_required,
    current_user
)
# 23. CHẠY ỨNG DỤNG
if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=5000,
        debug=True
    )