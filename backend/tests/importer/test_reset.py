# 清空匯入資料指令：沒有 --yes 不刪；有 --yes 只刪履歷與信件，保留帳號、職缺與存取紀錄
from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from backend import db
from backend.features.importer import reset


@pytest.fixture
def seeded(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "data" / "test.db")
    monkeypatch.setattr(db, "ROOT", tmp_path)
    monkeypatch.setattr(reset, "RAW_FOLDER", tmp_path / "data" / "emails")
    db.init_db()
    with closing(db.get_conn()) as c:
        c.execute("INSERT INTO users (id, name, email, password_hash, role) VALUES (1, '招募', 'r@t.test', 'x', 'recruiter')")
        c.execute(
            "INSERT INTO users (id, name, email, password_hash, role, department_id) VALUES "
            "(2, '主管', 'm@t.test', 'x', 'manager', (SELECT id FROM departments WHERE name = '研發部'))"
        )
        c.execute(
            "INSERT INTO jobs (id, title, department_id, recruiter_id, hiring_manager_id) VALUES "
            "(1, 'Java後端工程師', (SELECT id FROM departments WHERE name = '研發部'), 1, 2)"
        )
        c.execute("INSERT INTO resumes (id, name, source, email, received_at, job_id) VALUES (1, '王小明', '自行投遞', 'a@t.test', '2026-10-01 10:00:00', 1)")
        c.execute(
            "INSERT INTO processed_messages (message_id, kind, resume_id, via) VALUES ('<m1@t>', '應徵', 1, '自動收信')"
        )
        c.commit()
    raw = tmp_path / "data" / "emails" / "2026" / "a.eml"
    raw.parent.mkdir(parents=True)
    raw.write_bytes(b"x")
    (tmp_path / "data" / "emails" / ".gitkeep").write_text("")
    return tmp_path


def _count(table: str) -> int:
    with closing(sqlite3.connect(db.DB_PATH)) as c:
        return c.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def test_without_yes_nothing_is_deleted(seeded: Path) -> None:
    assert reset.main([]) == 1
    assert _count("resumes") == 1
    assert (seeded / "data" / "emails" / "2026" / "a.eml").exists()


def test_yes_clears_resume_data_but_keeps_accounts_and_jobs(seeded: Path) -> None:
    assert reset.main(["--yes"]) == 0
    assert _count("resumes") == 0
    assert _count("processed_messages") == 0
    assert _count("users") == 2
    assert _count("jobs") == 1
    assert not (seeded / "data" / "emails" / "2026" / "a.eml").exists()
    assert (seeded / "data" / "emails" / ".gitkeep").exists()  # 追蹤中的佔位檔保留


def test_backup_is_written_before_deleting(seeded: Path, tmp_path_factory: pytest.TempPathFactory) -> None:
    backup = tmp_path_factory.mktemp("backup")
    assert reset.main(["--yes", "--backup", str(backup)]) == 0
    assert _count("resumes") == 0
    with closing(sqlite3.connect(backup / "app.db")) as c:
        assert c.execute("SELECT COUNT(*) FROM resumes").fetchone()[0] == 1
    assert (backup / "emails" / "2026" / "a.eml").exists()
