from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.core import clock
from backend.core.security import hash_password
from backend.db import get_conn

PASSWORD = "Correct-horse-42"  # 12 碼以上，含英文與數字


class FakeClock:
    """取代 clock.now，讓測試可以快轉時間（閒置、鎖定到期）。"""

    def __init__(self, start: datetime) -> None:
        self.current = start

    def __call__(self) -> datetime:
        return self.current

    def advance(self, **kwargs) -> None:
        self.current = self.current + timedelta(**kwargs)


@pytest.fixture
def fake_clock(monkeypatch) -> FakeClock:
    fc = FakeClock(datetime(2026, 12, 7, 10, 0, tzinfo=clock.TAIPEI))
    monkeypatch.setattr(clock, "now", fc)
    return fc


@pytest.fixture
def db_path(tmp_path):
    return tmp_path / "test.db"


@pytest.fixture
def app(db_path):
    # 測試環境使用 http://testserver，因此關閉 Secure Cookie
    return create_app(db_path=db_path, cookie_secure=False)


@pytest.fixture
def client(app):
    return TestClient(app)


@pytest.fixture
def conn(app, db_path):
    connection = get_conn(db_path)
    yield connection
    connection.close()


@pytest.fixture
def make_user(conn):
    def _make(
        email: str,
        role: str = "admin",
        name: str = "測試使用者",
        password: str = PASSWORD,
        department=None,
        is_active: int = 1,
    ) -> int:
        if role == "manager" and department is None:
            department = "研發部"
        department_id = None
        if department is not None:
            department_id = conn.execute("SELECT id FROM departments WHERE name = ?", (department,)).fetchone()[0]
        cursor = conn.execute(
            "INSERT INTO users (name, email, password_hash, role, department_id, is_active) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (name, email, hash_password(password), role, department_id, is_active),
        )
        conn.commit()
        return cursor.lastrowid

    return _make


def login(client, email: str, password: str = PASSWORD):
    return client.post("/api/auth/login", json={"email": email, "password": password})


@pytest.fixture
def dept_id(conn):
    """部門名稱 → department_id（部門由 migration 建立）"""

    def _get(name: str) -> int:
        return conn.execute("SELECT id FROM departments WHERE name = ?", (name,)).fetchone()[0]

    return _get
