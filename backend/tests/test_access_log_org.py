import shutil
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend import db
from backend.core.access_log import ACTIONS, log_access
from backend.db import get_conn, init_db
from backend.tests.conftest import PASSWORD, login


def _admin(client, make_user):
    make_user("admin-log@example.com", role="admin")
    c = TestClient(client.app)
    assert login(c, "admin-log@example.com").status_code == 200
    return c


def _actions(conn, target_type, target_id):
    return [r[0] for r in conn.execute(
        "SELECT action FROM access_logs WHERE target_type = ? AND target_id = ? ORDER BY id",
        (target_type, target_id),
    ).fetchall()]


def test_team_changes_are_logged(client, make_user, conn):
    admin = _admin(client, make_user)
    rd = conn.execute("SELECT id FROM departments WHERE name = '研發部'").fetchone()[0]
    team = admin.post("/api/admin/teams", json={"name": "測試組", "department_id": rd}).json()["team"]
    admin.patch(f"/api/admin/teams/{team['id']}", json={"name": "測試組二"})
    admin.post(f"/api/admin/teams/{team['id']}/disable")
    admin.post(f"/api/admin/teams/{team['id']}/enable")

    assert _actions(conn, "team", team["id"]) == ["team_create", "team_update", "team_disable", "team_enable"]


def test_job_changes_are_logged(client, make_user, conn):
    admin = _admin(client, make_user)
    rd = conn.execute("SELECT id FROM departments WHERE name = '研發部'").fetchone()[0]
    rec = make_user("rec-log@example.com", role="recruiter")
    mgr = make_user("mgr-log@example.com", role="manager", department="研發部")
    job = admin.post("/api/admin/jobs", json={
        "title": "記錄測試職缺", "department_id": rd, "team_id": None,
        "recruiter_id": rec, "hiring_manager_id": mgr, "aliases": [],
    }).json()["job"]
    admin.patch(f"/api/admin/jobs/{job['id']}", json={"title": "記錄測試職缺改"})
    admin.post(f"/api/admin/jobs/{job['id']}/close")
    admin.post(f"/api/admin/jobs/{job['id']}/open")

    assert _actions(conn, "job", job["id"]) == ["job_create", "job_update", "job_close", "job_open"]
    actor = conn.execute("SELECT user_id FROM access_logs WHERE action = 'job_create'").fetchone()[0]
    assert actor == conn.execute("SELECT id FROM users WHERE email = 'admin-log@example.com'").fetchone()[0]


def test_new_actions_are_registered_and_logs_stay_append_only(conn):
    for action in ("job_create", "job_update", "job_open", "job_close",
                   "team_create", "team_update", "team_enable", "team_disable"):
        assert action in ACTIONS
        log_access(conn, action, target_type="x", target_id=1)
    conn.commit()
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("UPDATE access_logs SET action = 'logout'")


def test_migration_keeps_existing_log_rows(db_path, tmp_path, monkeypatch):
    # 建立只有基準結構（版本 3）的資料庫，寫入既有紀錄
    empty_dir = tmp_path / "no-migrations"
    empty_dir.mkdir()
    monkeypatch.setattr(db, "MIGRATIONS_DIR", empty_dir)
    init_db(db_path)
    c = get_conn(db_path)
    c.execute("INSERT INTO access_logs (occurred_at, action, target_type, target_id) "
              "VALUES ('2026-12-01 09:00:00', 'assign_job', 'resume', 7)")
    c.commit()
    c.close()

    # 套用真正的 migration
    monkeypatch.setattr(db, "MIGRATIONS_DIR", Path(db.__file__).resolve().parent / "migrations")
    init_db(db_path)
    c = get_conn(db_path)
    rows = c.execute("SELECT occurred_at, action, target_type, target_id FROM access_logs").fetchall()
    version = c.execute("PRAGMA user_version").fetchone()[0]
    c.close()
    assert [tuple(r) for r in rows] == [("2026-12-01 09:00:00", "assign_job", "resume", 7)]
    assert version == 4
