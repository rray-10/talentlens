# 履歷 API 測試用的暫存資料庫與固定資料
from __future__ import annotations

import sqlite3
from collections.abc import Callable, Iterator
from contextlib import closing
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend import db
from backend.app import create_app
from backend.core.security import hash_password
from backend.core.session import SESSION_COOKIE, create_session

# 使用者 id 固定；測試以正式登入權限（session cookie）切換身分
ADMIN, RECRUITER_A, RECRUITER_B, MANAGER_A, MANAGER_B = 1, 2, 3, 4, 5
JOB_A, JOB_B = 1, 2


@pytest.fixture
def conn(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[sqlite3.Connection]:
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    monkeypatch.delenv("TALENTLENS_DEV_USER_ID", raising=False)
    db.init_db()
    with closing(db.get_conn()) as c:
        c.executemany(
            "INSERT INTO users (id, name, email, password_hash, role, department_id) VALUES (?,?,?,?,?,(SELECT id FROM departments WHERE name = ?))",
            [
                (ADMIN, "管理員", "admin@t.test", "x", "admin", None),
                (RECRUITER_A, "林佳慧", "ra@t.test", "x", "recruiter", None),
                (RECRUITER_B, "王小明", "rb@t.test", "x", "recruiter", None),
                (MANAGER_A, "黃建宏", "ma@t.test", "x", "manager", "研發部"),
                # 原測試資料為「設計部」，部門清單中沒有此部門，暫歸研發部（待確認）
                (MANAGER_B, "吳美玲", "mb@t.test", "x", "manager", "研發部"),
            ],
        )
        c.executemany(
            "INSERT INTO jobs (id, title, department_id, recruiter_id, hiring_manager_id) "
            "VALUES (?,?,(SELECT id FROM departments WHERE name = ?),?,?)",
            [
                (JOB_A, "Java 後端工程師", "研發部", RECRUITER_A, MANAGER_A),
                (JOB_B, "UI／UX 設計師", "研發部", RECRUITER_B, MANAGER_B),
            ],
        )
        c.commit()
        yield c


ResumeFactory = Callable[..., int]


@pytest.fixture
def add_resume(conn: sqlite3.Connection) -> ResumeFactory:
    """新增一筆履歷，回傳 id。未指定的欄位用合理的預設值。"""
    counter = {"n": 0}

    def _add(**fields: object) -> int:
        counter["n"] += 1
        n = counter["n"]
        skills = fields.pop("skills", ())
        row: dict[str, object] = {
            "job_id": JOB_A,
            "received_at": f"2026-12-01 {n % 24:02d}:00:00",
            "name": f"應徵者{n}",
            "email": f"user{n}@example.com",
            "source": "A 人力銀行",
            **fields,
        }
        cols = ", ".join(row)
        marks = ", ".join("?" for _ in row)
        cur = conn.execute(f"INSERT INTO resumes ({cols}) VALUES ({marks})", list(row.values()))
        resume_id = int(cur.lastrowid or 0)
        conn.executemany(
            "INSERT INTO resume_skills (resume_id, skill) VALUES (?, ?)",
            [(resume_id, s) for s in skills],  # type: ignore[union-attr]
        )
        conn.commit()
        return resume_id

    return _add


@pytest.fixture
def forward(conn: sqlite3.Connection) -> Callable[[int, int, str], None]:
    def _forward(resume_id: int, manager_id: int, result: str = "成功") -> None:
        conn.execute(
            "INSERT INTO forwards (batch_id, resume_id, sender_id, recipient_id, subject, result, error_message)"
            " VALUES ('b', ?, ?, ?, 's', ?, ?)",
            (resume_id, RECRUITER_A, manager_id, result, None if result == "成功" else "寄送失敗"),
        )
        conn.commit()

    return _forward


@pytest.fixture
def client(conn: sqlite3.Connection) -> TestClient:
    # 與 conn 使用同一個暫存資料庫
    return TestClient(create_app(db_path=db.DB_PATH, cookie_secure=False))


def as_user(user_id: int) -> dict[str, str]:
    """以該使用者建立一個登入工作階段，回傳帶 session cookie 的標頭。"""
    with closing(db.get_conn()) as c:
        token = create_session(c, user_id)
        c.commit()
    return {"Cookie": f"{SESSION_COOKIE}={token}"}
