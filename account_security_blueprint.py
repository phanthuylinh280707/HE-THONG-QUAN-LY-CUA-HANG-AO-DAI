from flask import Blueprint, jsonify, request, session
from werkzeug.security import generate_password_hash

from last_login_tracker import format_last_login_label, record_user_login
from role_switch_service import ALLOWED_ROLES, can_manage_roles, switch_user_role
from self_password_service import change_own_password

account_security_bp = Blueprint("account_security_v2", __name__, url_prefix="/api/v2/security")

_USERS = {
    "admin": {
        "username": "admin",
        "fullname": "Quản Trị Viên",
        "role": "admin",
        "password_hash": generate_password_hash("Admin@123"),
        "last_login": None,
    },
    "manager": {
        "username": "manager",
        "fullname": "Quản Lý Cửa Hàng",
        "role": "manager",
        "password_hash": generate_password_hash("Manager@123"),
        "last_login": None,
    },
    "employee": {
        "username": "employee",
        "fullname": "Nhân Viên Bán Hàng",
        "role": "employee",
        "password_hash": generate_password_hash("Employee@123"),
        "last_login": None,
    },
}


def _active_username() -> str | None:
    if session.get("security_user"):
        return str(session["security_user"]).strip().lower()
    hdr = (request.headers.get("X-Security-User") or "").strip().lower()
    return hdr if hdr in _USERS else None


@account_security_bp.post("/login")
def api_login():
    data = request.get_json(silent=True) or request.form or {}
    uname = (data.get("username") or "").strip().lower()
    user = _USERS.get(uname)
    if not user:
        return jsonify({"success": False, "message": "Không tìm thấy tài khoản."}), 404

    stamp = record_user_login(user)
    session["security_user"] = uname
    return jsonify({
        "success": True,
        "username": uname,
        "role": user["role"],
        "last_login": stamp,
        "last_login_label": format_last_login_label(stamp),
    }), 200


@account_security_bp.post("/change-password")
def api_change_password():
    uname = _active_username()
    if not uname or uname not in _USERS:
        return jsonify({"success": False, "message": "Chưa đăng nhập."}), 401

    data = request.get_json(silent=True) or request.form or {}
    ok, msg = change_own_password(
        _USERS[uname],
        data.get("current_password", ""),
        data.get("new_password", ""),
        data.get("confirm_password"),
    )
    return jsonify({"success": ok, "message": msg}), (200 if ok else 400)


@account_security_bp.patch("/users/<target_username>/role")
def api_switch_role(target_username: str):
    actor = _active_username()
    if not actor or actor not in _USERS:
        return jsonify({"success": False, "message": "Chưa đăng nhập."}), 401

    actor_role = _USERS[actor]["role"]
    if not can_manage_roles(actor_role):
        return jsonify({"success": False, "message": "Không có quyền đổi vai trò."}), 403

    clean_target = (target_username or "").strip().lower()
    target = _USERS.get(clean_target)
    if not target:
        return jsonify({"success": False, "message": "Không tìm thấy tài khoản đích."}), 404

    data = request.get_json(silent=True) or request.form or {}
    ok, msg = switch_user_role(actor, actor_role, clean_target, target, data.get("role", ""))
    return jsonify({
        "success": ok,
        "message": msg,
        "username": clean_target,
        "role": target["role"],
        "roles": list(ALLOWED_ROLES),
    }), (200 if ok else 400)