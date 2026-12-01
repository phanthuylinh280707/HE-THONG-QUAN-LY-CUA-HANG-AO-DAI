import os
from functools import wraps
from flask import Blueprint, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")


def _hash_password(plain_password: str) -> str:
    return generate_password_hash((plain_password or "").strip())


# Lưu tạm trong bộ nhớ cho giai đoạn đầu; khi nối DB sẽ đổi sang truy vấn bảng tài khoản
_USERS_STORE = {
    "quanly_aodai": {
        "id": 1,
        "fullname": "Quản Lý Cửa Hàng Áo Dài",
        "role": "manager",
        "password_hash": _hash_password(os.getenv("ADMIN_DEMO_PASS", "AoDai@2026")),
        "active": True,
    }
}


def _authenticate(username: str, password: str) -> dict | None:
    clean_username = (username or "").strip().lower()
    if not clean_username or not password:
        return None

    user = _USERS_STORE.get(clean_username)
    if not user or not user.get("active", True):
        return None

    if not check_password_hash(user["password_hash"], password):
        return None

    return {
        "user_id": user["id"],
        "username": clean_username,
        "fullname": user["fullname"],
        "role": user.get("role", "staff"),
    }


def login_required(f):
    """Dùng cho các route cần đăng nhập (quản lý áo dài, đơn hàng, khách hàng)."""
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user_id" not in session:
            return jsonify({"success": False, "message": "Vui lòng đăng nhập trước."}), 401
        return f(*args, **kwargs)
    return decorated


@auth_bp.post("/login")
def login():
    data = request.get_json(silent=True) or request.form
    user = _authenticate(data.get("username", ""), data.get("password", ""))
    if not user:
        return jsonify({"success": False, "message": "Sai tài khoản hoặc mật khẩu."}), 401

    session.clear()
    session.update({
        "user_id": user["user_id"],
        "username": user["username"],
        "fullname": user["fullname"],
        "role": user["role"],
    })
    session.permanent = True

    return jsonify({
        "success": True,
        "message": "Đăng nhập thành công.",
        "user": {
            "username": user["username"],
            "fullname": user["fullname"],
            "role": user["role"],
        },
    }), 200


@auth_bp.post("/logout")
@login_required
def logout():
    session.clear()
    return jsonify({"success": True, "message": "Đã đăng xuất."}), 200


@auth_bp.get("/me")
@login_required
def me():
    return jsonify({
        "success": True,
        "user": {
            "user_id": session.get("user_id"),
            "username": session.get("username"),
            "fullname": session.get("fullname"),
            "role": session.get("role"),
        },
    }), 200