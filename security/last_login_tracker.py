from datetime import datetime, timezone
from typing import Any, Dict, Optional


class LastLoginTracker:
    """Quản lý thời điểm đăng nhập gần nhất (last_login) trên SQL Server / SQLite."""

    def __init__(self, get_db_connection):
        self.get_db_connection = get_db_connection

    def ensure_column_exists(self) -> None:
        sql = """
        IF COL_LENGTH('Users', 'last_login') IS NULL
        BEGIN
            ALTER TABLE Users ADD last_login DATETIME2 NULL;
        END
        """
        try:
            with self.get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(sql)
                conn.commit()
        except Exception:
            pass

    def record_login(self, user_id: int) -> str:
        self.ensure_column_exists()
        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
        now_iso = now_utc.strftime("%Y-%m-%d %H:%M:%S")
        sql = "UPDATE users SET last_login = ? WHERE id = ?"
        try:
            with self.get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(sql, (now_iso, user_id))
                conn.commit()
        except Exception:
            pass
        return now_utc.strftime("%d/%m/%Y %H:%M:%S")

    def get_last_login(self, user_id: int) -> Dict[str, Any]:
        self.ensure_column_exists()
        sql = "SELECT id, username, role, last_login FROM users WHERE id = ?"
        try:
            with self.get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(sql, (user_id,))
                row = cursor.fetchone()
        except Exception:
            return {"found": False, "last_login": None}

        if not row:
            return {"found": False, "last_login": None}

        raw_dt: Optional[datetime] = row[3]

        if hasattr(raw_dt, "strftime"):
            formatted = raw_dt.strftime("%d/%m/%Y %H:%M:%S")
        elif raw_dt:
            try:
                parsed_dt = datetime.fromisoformat(str(raw_dt).replace("Z", "+00:00"))
                formatted = parsed_dt.strftime("%d/%m/%Y %H:%M:%S")
            except (TypeError, ValueError):
                formatted = str(raw_dt)
        else:
            formatted = "Chưa ghi nhận"
        return {
            "found": True,
            "user_id": row[0],
            "username": row[1],
            "role": row[2],
            "last_login": formatted,
        }
