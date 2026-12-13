import sqlite3

import pytest

from backend import db
from backend.db import get_conn, init_db


def _version(path) -> int:
    conn = get_conn(path)
    try:
        return conn.execute("PRAGMA user_version").fetchone()[0]
    finally:
        conn.close()


def test_init_db_creates_baseline_and_applies_migrations(db_path):
    init_db(db_path)

    conn = get_conn(db_path)
    tables = {row["name"] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    conn.close()

    assert {"departments", "teams", "users", "jobs", "job_aliases", "sessions", "access_logs", "email_raw_fields"} <= tables
    assert _version(db_path) == 15


def test_init_db_is_idempotent(db_path):
    init_db(db_path)
    init_db(db_path)
    assert _version(db_path) == 15


def test_failed_migration_rolls_back_and_keeps_version(db_path, tmp_path, monkeypatch):
    init_db(db_path)
    migrations = tmp_path / "migrations"
    migrations.mkdir()
    (migrations / "0010_broken.sql").write_text(
        "ALTER TABLE users ADD COLUMN temp_col TEXT;\nCREATE TABLE ;", encoding="utf-8"
    )
    monkeypatch.setattr(db, "MIGRATIONS_DIR", migrations)

    with pytest.raises(Exception):
        init_db(db_path)

    assert _version(db_path) == 15
    conn = get_conn(db_path)
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(users)")}
    conn.close()
    assert "temp_col" not in columns


def test_migration_0005_keeps_existing_email_and_cascades_raw_fields(db_path, tmp_path, monkeypatch):
    migrations = db.MIGRATIONS_DIR
    old_migrations = tmp_path / "old-migrations"
    old_migrations.mkdir()
    migration_0004 = "0004_access_log_org_actions.sql"
    (old_migrations / migration_0004).write_bytes((migrations / migration_0004).read_bytes())
    monkeypatch.setattr(db, "MIGRATIONS_DIR", old_migrations)
    init_db(db_path)
    assert _version(db_path) == 4
    received_at = "2026-12-09 10:00:00"
    conn = get_conn(db_path)
    try:
        resume_id = conn.execute("INSERT INTO resumes (received_at) VALUES (?)", (received_at,)).lastrowid
        email_id = conn.execute(
            "INSERT INTO emails (resume_id, sender, received_at) VALUES (?, ?, ?)",
            (resume_id, "candidate@example.com", received_at),
        ).lastrowid
        conn.commit()
    finally:
        conn.close()

    monkeypatch.setattr(db, "MIGRATIONS_DIR", migrations)
    init_db(db_path)
    assert _version(db_path) == 15
    conn = get_conn(db_path)
    try:
        assert conn.execute("SELECT sender FROM emails WHERE id = ?", (email_id,)).fetchone()[0] == "candidate@example.com"
        insert = "INSERT INTO email_raw_fields (email_id, section, field, value, is_sensitive) VALUES (?, ?, ?, ?, ?)"
        conn.execute(insert, (email_id, "基本資料", "國籍", "測試值", 1))
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(insert, (email_id, "基本資料", "國籍", "重複值", 1))
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(insert, (email_id, "基本資料", "姓名", "測試值", 2))
        conn.execute("DELETE FROM resumes WHERE id = ?", (resume_id,))
        assert conn.execute("SELECT COUNT(*) FROM email_raw_fields").fetchone()[0] == 0
    finally:
        conn.close()


def test_access_log_retention_allows_only_expired_rows_to_be_deleted(db_path):
    from backend.core.access_log import purge_expired_access_logs

    init_db(db_path)
    conn = get_conn(db_path)
    conn.execute(
        "INSERT INTO access_logs (occurred_at, action) VALUES (datetime('now','+8 hours','-3 years'), 'logout')"
    )
    conn.execute(
        "INSERT INTO access_logs (occurred_at, action) VALUES (datetime('now','+8 hours','-1 years'), 'logout')"
    )
    conn.commit()

    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("DELETE FROM access_logs WHERE occurred_at > datetime('now','+8 hours','-2 years')")

    removed = purge_expired_access_logs(conn)
    remaining = conn.execute("SELECT COUNT(*) FROM access_logs").fetchone()[0]
    conn.close()

    assert removed == 1
    assert remaining == 1


# ---------- 基準結構的關鍵規則 ----------

@pytest.fixture
def base(db_path):
    init_db(db_path)
    conn = get_conn(db_path)
    yield conn
    conn.close()


def _manager(conn, email, dept="研發部", team_id=None):
    dept_id = conn.execute("SELECT id FROM departments WHERE name = ?", (dept,)).fetchone()[0]
    cur = conn.execute(
        "INSERT INTO users (name, email, password_hash, role, department_id, team_id) "
        "VALUES (?, ?, 'h', 'manager', ?, ?)",
        (email, email, dept_id, team_id),
    )
    return cur.lastrowid


def _recruiter(conn, email):
    cur = conn.execute(
        "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, 'h', 'recruiter')", (email, email)
    )
    return cur.lastrowid


def test_team_must_belong_to_the_same_department(base):
    dept_rd = base.execute("SELECT id FROM departments WHERE name = '研發部'").fetchone()[0]
    dept_ops = base.execute("SELECT id FROM departments WHERE name = '營運部'").fetchone()[0]
    base.execute("INSERT INTO teams (department_id, name) VALUES (?, '後端組')", (dept_rd,))
    backend_team = base.execute("SELECT id FROM teams WHERE name = '後端組'").fetchone()[0]

    with pytest.raises(sqlite3.IntegrityError):
        base.execute(
            "INSERT INTO users (name, email, password_hash, role, department_id, team_id) "
            "VALUES ('x', 'x@x.com', 'h', 'manager', ?, ?)",
            (dept_ops, backend_team),
        )


def test_job_requires_active_hiring_manager_and_recruiter(base):
    rec = _recruiter(base, "rec@x.com")
    mgr = _manager(base, "mgr@x.com")
    dept = base.execute("SELECT id FROM departments WHERE name = '研發部'").fetchone()[0]

    with pytest.raises(sqlite3.IntegrityError):
        base.execute(
            "INSERT INTO jobs (title, department_id, recruiter_id, hiring_manager_id) VALUES ('A', ?, ?, ?)",
            (dept, rec, rec),
        )
    with pytest.raises(sqlite3.IntegrityError):
        base.execute(
            "INSERT INTO jobs (title, department_id, recruiter_id, hiring_manager_id) VALUES ('B', ?, ?, ?)",
            (dept, mgr, mgr),
        )

    base.execute(
        "INSERT INTO jobs (title, department_id, recruiter_id, hiring_manager_id) VALUES ('C', ?, ?, ?)",
        (dept, rec, mgr),
    )
    base.commit()


def test_manager_with_jobs_cannot_be_disabled_at_database_level(base):
    rec = _recruiter(base, "rec2@x.com")
    mgr = _manager(base, "mgr2@x.com")
    dept = base.execute("SELECT id FROM departments WHERE name = '研發部'").fetchone()[0]
    base.execute(
        "INSERT INTO jobs (title, department_id, recruiter_id, hiring_manager_id) VALUES ('D', ?, ?, ?)",
        (dept, rec, mgr),
    )
    base.commit()

    with pytest.raises(sqlite3.IntegrityError):
        base.execute("UPDATE users SET is_active = 0 WHERE id = ?", (mgr,))


def test_pending_resume_is_listed_in_pending_view_and_assignment_is_logged(base):
    rec = _recruiter(base, "rec3@x.com")
    mgr = _manager(base, "mgr3@x.com")
    dept = base.execute("SELECT id FROM departments WHERE name = '研發部'").fetchone()[0]
    job = base.execute(
        "INSERT INTO jobs (title, department_id, recruiter_id, hiring_manager_id) VALUES ('E', ?, ?, ?)",
        (dept, rec, mgr),
    ).lastrowid
    resume = base.execute(
        "INSERT INTO resumes (received_at, name) VALUES ('2026-12-07 10:00:00', '待指派人選')"
    ).lastrowid
    base.commit()

    pending = [r["id"] for r in base.execute("SELECT id FROM v_pending_assignment").fetchall()]
    assert pending == [resume]
    assert base.execute("SELECT job_title FROM v_resume_base WHERE id = ?", (resume,)).fetchone()[0] == "待指派"

    base.execute(
        "UPDATE resumes SET job_id = ?, job_assigned_by = ?, job_assigned_at = '2026-12-07 10:05:00' WHERE id = ?",
        (job, rec, resume),
    )
    base.commit()

    assert base.execute("SELECT COUNT(*) FROM v_pending_assignment").fetchone()[0] == 0
    events = [r["event"] for r in base.execute(
        "SELECT event FROM status_history WHERE resume_id = ? ORDER BY id", (resume,)
    ).fetchall()]
    assert events == ["建立", "指派"]


def test_old_database_version_is_rejected_with_clear_message(db_path):
    init_db(db_path)
    conn = get_conn(db_path)
    conn.execute("PRAGMA user_version = 16")  # 比程式知道的最新版本（15）還新
    conn.commit()
    conn.close()

    with pytest.raises(RuntimeError, match="刪除該檔案"):
        init_db(db_path)


def test_pre_baseline_database_is_rejected(db_path):
    init_db(db_path)
    conn = get_conn(db_path)
    conn.execute("PRAGMA user_version = 2")
    conn.commit()
    conn.close()

    with pytest.raises(RuntimeError):
        init_db(db_path)

