import sqlite3
import pytest
from security.last_login_tracker import LastLoginTracker
from security.role_switch_service import RoleSwitchService
from self_password_service import SelfPasswordService


class _SQLiteCompatCursor:
    def __init__(self, cur):
        self._cur = cur

    def execute(self, sql, params=()):
        if "COL_LENGTH('Users', 'last_login')" in sql:
            cols = [r[1] for r in self._cur.execute("PRAGMA table_info(Users)").fetchall()]
            if "last_login" not in cols:
                self._cur.execute("ALTER TABLE Users ADD COLUMN last_login TEXT")
            return self
        self._cur.execute(sql, params)
        return self

    def fetchone(self):
        return self._cur.fetchone()

    def fetchall(self):
        return self._cur.fetchall()


class _SQLiteCompatConn:
    def __init__(self, conn):
        self._conn = conn

    def cursor(self):
        return _SQLiteCompatCursor(self._conn.cursor())

    def commit(self):
        self._conn.commit()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        pass


@pytest.fixture
def db_factory():
    shared = sqlite3.connect(":memory:")
    shared.execute(
        "CREATE TABLE Users (id INTEGER PRIMARY KEY, username TEXT, password TEXT, role TEXT)"
    )
    shared.execute(
        "INSERT INTO Users (id, username, password, role) VALUES (1, 'admin01', '123456', 'admin')"
    )
    shared.execute(
        "INSERT INTO Users (id, username, password, role) VALUES (2, 'nv01', '123456', 'employee')"
    )
    shared.commit()
    yield lambda: _SQLiteCompatConn(shared)
    shared.close()


def test_last_login_record_and_format(db_factory):
    tracker = LastLoginTracker(db_factory)
    assert tracker.get_last_login(1)["last_login"] == "Chưa ghi nhận"
    recorded = tracker.record_login(1)
    assert tracker.get_last_login(1)["last_login"] == recorded


def test_self_password_change_edge_cases(db_factory):
    svc = SelfPasswordService(db_factory)
    assert not svc.change_password(2, "123456", "123", "123")[0]
    assert not svc.change_password(2, "sai_mat_khau", "abcdef", "abcdef")[0]
    assert not svc.change_password(2, "123456", "123456", "123456")[0]
    assert svc.change_password(2, "123456", "newpass99", "newpass99")[0]


def test_role_switch_permissions(db_factory):
    LastLoginTracker(db_factory).ensure_column_exists()
    role_svc = RoleSwitchService(db_factory)
    assert not role_svc.switch_role("employee", 2, "admin")[0]
    assert not role_svc.switch_role("manager", 2, "admin")[0]
    assert role_svc.switch_role("admin", 2, "manager")[0]