from flask import Blueprint, jsonify, request, session
from security.last_login_tracker import LastLoginTracker
from security.role_switch_service import RoleSwitchService
from security.self_password_service import SelfPasswordService


def create_account_security_blueprint(get_db_connection) -> Blueprint:
    bp = Blueprint("account_security", __name__, url_prefix="/api/security")

    login_tracker = LastLoginTracker(get_db_connection)
    password_service = SelfPasswordService(get_db_connection)
    role_service = RoleSwitchService(get_db_connection)

    @bp.route("/status", methods=["GET"])
    def security_status():
        user_id = session.get("user_id")
        if not user_id:
            return jsonify({"authenticated": False, "message": "Chưa đăng nhập"}), 401

        info = login_tracker.get_last_login(user_id)
        return jsonify(
            {
                "authenticated": True,
                "user_id": user_id,
                "username": session.get("username") or info.get("username"),
                "role": session.get("role") or info.get("role"),
                "last_login": info.get("last_login"),
            }
        )

    @bp.route("/change-password", methods=["POST"])
    def api_change_password():
        user_id = session.get("user_id")
        if not user_id:
            return jsonify({"success": False, "message": "Vui lòng đăng nhập lại."}), 401

        data = request.get_json(silent=True) or {}
        ok, msg = password_service.change_password(
            user_id=user_id,
            current_password=data.get("current_password", ""),
            new_password=data.get("new_password", ""),
            confirm_password=data.get("confirm_password", ""),
        )
        return jsonify({"success": ok, "message": msg}), (200 if ok else 400)

    @bp.route("/accounts", methods=["GET"])
    def api_list_accounts():
        actor_role = session.get("role", "employee")
        if actor_role not in ("admin", "manager"):
            return jsonify({"success": False, "message": "Không đủ quyền truy cập."}), 403

        return jsonify({"success": True, "accounts": role_service.list_accounts()})

    @bp.route("/switch-role", methods=["POST"])
    def api_switch_role():
        actor_role = session.get("role", "employee")
        data = request.get_json(silent=True) or {}
        target_user_id = data.get("user_id")
        new_role = data.get("role")

        if not target_user_id:
            return jsonify({"success": False, "message": "Thiếu user_id cần đổi vai trò."}), 400

        ok, msg = role_service.switch_role(
            actor_role=actor_role,
            target_user_id=int(target_user_id),
            new_role=new_role,
        )
        if ok and int(target_user_id) == session.get("user_id"):
            session["role"] = new_role.strip().lower()

        return jsonify({"success": ok, "message": msg}), (200 if ok else 400)

    return bp