from werkzeug.security import check_password_hash, generate_password_hash


def validate_new_password(current_password: str, new_password: str, confirm_password: str | None = None) -> tuple[bool, str]:
    curr = (current_password or "").strip()
    nxt = (new_password or "").strip()
    if not curr or not nxt:
        return False, "Vui lòng nhập đầy đủ mật khẩu hiện tại và mật khẩu mới."
    if len(nxt) < 6:
        return False, "Mật khẩu mới phải có ít nhất 6 ký tự."
    if confirm_password is not None and nxt != (confirm_password or "").strip():
        return False, "Xác nhận mật khẩu mới không khớp."
    return True, "Hợp lệ."


def change_own_password(user_record: dict, current_password: str, new_password: str, confirm_password: str | None = None) -> tuple[bool, str]:
    ok, msg = validate_new_password(current_password, new_password, confirm_password)
    if not ok:
        return False, msg

    stored_hash = user_record.get("password_hash") or ""
    if not check_password_hash(stored_hash, (current_password or "").strip()):
        return False, "Mật khẩu hiện tại không đúng."

    clean_new = (new_password or "").strip()
    if check_password_hash(stored_hash, clean_new):
        return False, "Mật khẩu mới phải khác mật khẩu hiện tại."

    user_record["password_hash"] = generate_password_hash(clean_new)
    return True, "Đổi mật khẩu thành công."