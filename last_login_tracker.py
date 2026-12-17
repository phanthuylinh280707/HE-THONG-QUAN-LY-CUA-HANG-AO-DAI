from datetime import datetime, timezone


def current_utc_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def record_user_login(user_record: dict) -> str:
    stamp = current_utc_timestamp()
    user_record["last_login"] = stamp
    return stamp


def format_last_login_label(last_login_value: str | None) -> str:
    if not last_login_value:
        return "Chưa đăng nhập"
    return str(last_login_value)