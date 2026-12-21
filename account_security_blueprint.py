from flask import Blueprint, has_app_context, jsonify, request, session
from flask_login import current_user
from models import ROLES, User, db
from security.last_login_tracker import LastLoginTracker
from security.role_switch_service import RoleSwitchService
from self_password_service import SelfPasswordService


def _resolve_actor():
    if getattr(current_user, "is_authenticated", False):
        return current_user.id, current_user.username, (current_user.role or "employee").lower()
    uid = session.get("user_id")
    if uid:
        return uid, session.get("username"), (session.get("role") or "employee").lower()
    return None, None, "employee"


def create_account_security_blueprint(get_db_connection) -> Blueprint:
    bp = Blueprint("account_security", __name__, url_prefix="/api/security")

    login_tracker = LastLoginTracker(get_db_connection)
    password_service = SelfPasswordService(get_db_connection)
    role_service = RoleSwitchService(get_db_connection)

    @bp.route("/status", methods=["GET"])
    def security_status():
        user_id, username, role = _resolve_actor()
        if not user_id:
            return jsonify({"authenticated": False, "message": "Chưa đăng nhập"}), 401

        if has_app_context():
            user = db.session.get(User, int(user_id))
            if user:
                last_login = (
                    user.last_login.strftime("%d/%m/%Y %H:%M:%S")
                    if user.last_login
                    else "Chưa ghi nhận"
                )
                return jsonify(
                    {
                        "authenticated": True,
                        "user_id": user.id,
                        "username": user.username,
                        "role": (user.role or "employee").lower(),
                        "last_login": last_login,
                    }
                )

        info = login_tracker.get_last_login(user_id)
        return jsonify(
            {
                "authenticated": True,
                "user_id": user_id,
                "username": username or info.get("username"),
                "role": role or info.get("role"),
                "last_login": info.get("last_login"),
            }
        )

    @bp.route("/change-password", methods=["POST"])
    def api_change_password():
        user_id, _, _ = _resolve_actor()
        if not user_id:
            return jsonify({"success": False, "message": "Vui lòng đăng nhập lại."}), 401

        data = request.get_json(silent=True) or {}
        current_password = data.get("current_password", "")
        new_password = data.get("new_password", "")
        confirm_password = data.get("confirm_password", "")

        if has_app_context():
            user = db.session.get(User, int(user_id))
            if user:
                if not current_password or not new_password or not confirm_password:
                    return jsonify({"success": False, "message": "Vui lòng nhập đầy đủ mật khẩu hiện tại và mật khẩu mới."}), 400
                if len(new_password) < SelfPasswordService.MIN_LENGTH:
                    return jsonify({"success": False, "message": f"Mật khẩu mới phải có ít nhất {SelfPasswordService.MIN_LENGTH} ký tự."}), 400
                if new_password != confirm_password:
                    return jsonify({"success": False, "message": "Xác nhận mật khẩu mới không khớp."}), 400
                if current_password == new_password:
                    return jsonify({"success": False, "message": "Mật khẩu mới không được trùng với mật khẩu hiện tại."}), 400
                if not user.check_password(current_password):
                    return jsonify({"success": False, "message": "Mật khẩu hiện tại không chính xác."}), 400
                user.set_password(new_password)
                db.session.commit()
                return jsonify({"success": True, "message": "Đổi mật khẩu thành công."}), 200

        ok, msg = password_service.change_password(
            user_id=user_id,
            current_password=current_password,
            new_password=new_password,
            confirm_password=confirm_password,
        )
        return jsonify({"success": ok, "message": msg}), (200 if ok else 400)

    @bp.route("/accounts", methods=["GET"])
    def api_list_accounts():
        user_id, _, actor_role = _resolve_actor()
        if not user_id:
            return jsonify({"success": False, "message": "Vui lòng đăng nhập lại."}), 401
        if actor_role not in ("admin", "manager"):
            return jsonify({"success": False, "message": "Không đủ quyền truy cập."}), 403

        if has_app_context():
            users = User.query.order_by(User.id.asc()).all()
            return jsonify(
                {
                    "success": True,
                    "accounts": [
                        {
                            "id": u.id,
                            "username": u.username,
                            "role": (u.role or "employee").lower(),
                            "role_label": RoleSwitchService.ROLE_LABELS.get((u.role or "employee").lower(), u.role),
                            "last_login": u.last_login.strftime("%d/%m/%Y %H:%M:%S") if u.last_login else "Chưa đăng nhập",
                        }
                        for u in users
                    ],
                }
            )

        return jsonify({"success": True, "accounts": role_service.list_accounts()})

    @bp.route("/switch-role", methods=["POST"])
    def api_switch_role():
        user_id, _, actor_role = _resolve_actor()
        if not user_id:
            return jsonify({"success": False, "message": "Vui lòng đăng nhập lại."}), 401

        data = request.get_json(silent=True) or {}
        target_user_id = data.get("user_id")
        new_role = (data.get("role") or "").strip().lower()

        if not target_user_id:
            return jsonify({"success": False, "message": "Thiếu user_id cần đổi vai trò."}), 400

        if has_app_context():
            if new_role not in ROLES:
                return jsonify({"success": False, "message": "Vai trò không hợp lệ. Chỉ chấp nhận: admin, manager, employee."}), 400
            if actor_role not in ("admin", "manager"):
                return jsonify({"success": False, "message": "Bạn không có quyền thay đổi vai trò tài khoản."}), 403
            if actor_role == "manager" and new_role == "admin":
                return jsonify({"success": False, "message": "Quản lý không thể cấp quyền Quản trị viên (admin)."}), 400
            target_user = db.session.get(User, int(target_user_id))
            if not target_user:
                return jsonify({"success": False, "message": "Không tìm thấy tài khoản cần đổi vai trò."}), 400
            target_user.role = new_role
            db.session.commit()
            if int(target_user_id) == int(user_id):
                session["role"] = new_role
            return jsonify({"success": True, "message": f"Đã cập nhật vai trò của {target_user.username} thành {new_role}."}), 200

        ok, msg = role_service.switch_role(
            actor_role=actor_role,
            target_user_id=int(target_user_id),
            new_role=new_role,
        )
        if ok and int(target_user_id) == int(user_id):
            session["role"] = new_role

        return jsonify({"success": ok, "message": msg}), (200 if ok else 400)

    return bp