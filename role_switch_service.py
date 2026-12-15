ALLOWED_ROLES = ("admin", "manager", "employee")
ROLE_MANAGERS = {"admin", "manager"}


def can_manage_roles(actor_role: str | None) -> bool:
    return (actor_role or "").strip().lower() in ROLE_MANAGERS


def normalize_role(role_value: str | None) -> str | None:
    clean = (role_value or "").strip().lower()
    return clean if clean in ALLOWED_ROLES else None


def switch_user_role(
    actor_username: str,
    actor_role: str,
    target_username: str,
    target_record: dict,
    new_role: str,
) -> tuple[bool, str]:
    if not can_manage_roles(actor_role):
        return False, "Bạn không có quyền đổi vai trò tài khoản."

    normalized = normalize_role(new_role)
    if not normalized:
        return False, "Vai trò chỉ hỗ trợ: admin, manager, employee."

    clean_actor = (actor_username or "").strip().lower()
    clean_target = (target_username or "").strip().lower()
    if clean_actor == clean_target and (actor_role or "").strip().lower() == "admin" and normalized != "admin":
        return False, "Admin không thể tự hạ vai trò của chính mình."

    target_record["role"] = normalized
    return True, f"Đã cập nhật vai trò của {clean_target} thành {normalized}."