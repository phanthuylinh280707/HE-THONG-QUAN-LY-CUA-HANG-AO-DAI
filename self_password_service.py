from typing import Tuple
from werkzeug.security import check_password_hash, generate_password_hash


class SelfPasswordService:
    """Dịch vụ tự đổi mật khẩu cho nhân viên / quản lý đang đăng nhập."""

    MIN_LENGTH = 6

    def __init__(self, get_db_connection):
        self.get_db_connection = get_db_connection

    def _verify_password(self, stored_password: str, plain_password: str) -> bool:
        if not stored_password:
            return False
        if stored_password.startswith(("pbkdf2:", "scrypt:")):
            return check_password_hash(stored_password, plain_password)
        return stored_password == plain_password

    def change_password(
        self,
        user_id: int,
        current_password: str,
        new_password: str,
        confirm_password: str,
    ) -> Tuple[bool, str]:
        if not current_password or not new_password or not confirm_password:
            return False, "Vui lòng nhập đầy đủ mật khẩu hiện tại và mật khẩu mới."

        if len(new_password) < self.MIN_LENGTH:
            return False, f"Mật khẩu mới phải có ít nhất {self.MIN_LENGTH} ký tự."

        if new_password != confirm_password:
            return False, "Xác nhận mật khẩu mới không khớp."

        if current_password == new_password:
            return False, "Mật khẩu mới không được trùng với mật khẩu hiện tại."

        with self.get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT password FROM Users WHERE id = ?", (user_id,))
            row = cursor.fetchone()
            if not row:
                return False, "Không tìm thấy tài khoản người dùng."

            if not self._verify_password(row[0], current_password):
                return False, "Mật khẩu hiện tại không chính xác."

            hashed = generate_password_hash(new_password)
            cursor.execute(
                "UPDATE Users SET password = ? WHERE id = ?",
                (hashed, user_id),
            )
            conn.commit()

        return True, "Đổi mật khẩu thành công."