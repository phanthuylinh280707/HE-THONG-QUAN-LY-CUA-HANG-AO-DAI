from functools import wraps
from flask import jsonify, session


def login_required_api(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = session.get("user")
        if not user or not user.get("id"):
            return jsonify({"error": "Unauthorized", "message": "Vui lòng đăng nhập."}), 401
        return fn(*args, **kwargs)

    return wrapper


def roles_required_api(*allowed_roles):
    normalized_roles = {r.lower() for r in allowed_roles}

    def decorator(fn):
        @wraps(fn)
        @login_required_api
        def wrapper(*args, **kwargs):
            user = session.get("user") or {}
            role = (user.get("role") or "").lower()
            if role not in normalized_roles:
                return jsonify({"error": "Forbidden", "message": "Bạn không có quyền truy cập."}), 403
            return fn(*args, **kwargs)

        return wrapper

    return decorator
