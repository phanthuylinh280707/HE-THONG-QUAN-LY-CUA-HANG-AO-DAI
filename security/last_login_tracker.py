from datetime import datetime, timezone
from typing import Any, Dict, Optional


class LastLoginTracker:
    """Quản lý thời điểm đăng nhập gần nhất (last_login) trên SQL Server."""

    def __init__(self, get_db_connection):
        self.get_db_connection = get_db_connection

    def ensure_column_exists(self) -> None:
        sql = """
        IF COL_LENGTH('Users', 'last_login') IS NULL
        BEGIN
            ALTER TABLE Users ADD last_login DATETIME2 NULL;
        END
        """
        with self.get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(sql)
            conn.commit()

    def record_login(self, user_id: int) -> str:
        self.ensure_column_exists()
        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
        sql = "UPDATE Users SET last_login = ? WHERE id = ?"
        with self.get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(sql, (now_utc, user_id))
            conn.commit()
        return now_utc.strftime("%d/%m/%Y %H:%M:%S")

    def get_last_login(self, user_id: int) -> Dict[str, Any]:
        self.ensure_column_exists()
        sql = "SELECT id, username, role, last_login FROM Users WHERE id = ?"
        with self.get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(sql, (user_id,))
            row = cursor.fetchone()

        if not row:
            return {"found": False, "last_login": None}

        raw_dt: Optional[datetime] = row[3]
        formatted = raw_dt.strftime("%d/%m/%Y %H:%M:%S") if raw_dt else "Chưa ghi nhận"
        return {
            "found": True,
            "user_id": row[0],
            "username": row[1],
            "role": row[2],
            "last_login": formatted,
        }