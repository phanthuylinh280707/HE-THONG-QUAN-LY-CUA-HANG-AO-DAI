from typing import Dict, List, Tuple


class RoleSwitchService:
    """Quản lý phân quyền và chuyển đổi vai trò (admin, manager, employee)."""

    ALLOWED_ROLES = ("admin", "manager", "employee")
    ROLE_LABELS = {
        "admin": "Quản trị viên (Admin)",
        "manager": "Quản lý cửa hàng (Manager)",
        "employee": "Nhân viên bán hàng (Employee)",
    }

    def __init__(self, get_db_connection):
        self.get_db_connection = get_db_connection

    def list_accounts(self) -> List[Dict]:
        sql = "SELECT id, username, role, last_login FROM Users ORDER BY id ASC"
        with self.get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(sql)
            rows = cursor.fetchall()

        result = []
        for row in rows:
            role_key = (row[2] or "employee").lower()
            result.append(
                {
                    "id": row[0],
                    "username": row[1],
                    "role": role_key,
                    "role_label": self.ROLE_LABELS.get(role_key, role_key),
                    "last_login": row[3].strftime("%d/%m/%Y %H:%M:%S") if row[3] else "Chưa đăng nhập",
                }
            )
        return result

    def switch_role(
        self,
        actor_role: str,
        target_user_id: int,
        new_role: str,
    ) -> Tuple[bool, str]:
        normalized_role = (new_role or "").strip().lower()
        normalized_actor = (actor_role or "").strip().lower()

        if normalized_role not in self.ALLOWED_ROLES:
            return False, "Vai trò không hợp lệ. Chỉ chấp nhận: admin, manager, employee."

        if normalized_actor not in ("admin", "manager"):
            return False, "Bạn không có quyền thay đổi vai trò tài khoản."

        if normalized_actor == "manager" and normalized_role == "admin":
            return False, "Quản lý không thể cấp quyền Quản trị viên (admin)."

        with self.get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id, username, role FROM Users WHERE id = ?", (target_user_id,))
            target = cursor.fetchone()
            if not target:
                return False, "Không tìm thấy tài khoản cần đổi vai trò."

            cursor.execute(
                "UPDATE Users SET role = ? WHERE id = ?",
                (normalized_role, target_user_id),
            )
            conn.commit()

        return True, f"Đã cập nhật vai trò của {target[1]} thành {normalized_role}."