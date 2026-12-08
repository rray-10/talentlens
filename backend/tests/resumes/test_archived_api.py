# P05 已封存履歷：列表（GET /api/resumes/archived）與永久刪除（僅管理員）
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend import db

from .conftest import ADMIN, MANAGER_A, RECRUITER_A, RECRUITER_B, ResumeFactory, as_user


def archived_list(client: TestClient, user: int = ADMIN, query: str = ""):
    return client.get(f"/api/resumes/archived{query}", headers=as_user(user))


def archive(conn: sqlite3.Connection, resume_id: int, reason: str = "不符資格", by: int = ADMIN) -> None:
    conn.execute(
        "UPDATE resumes SET archived_at = '2026-12-02 09:00:00', archive_reason = ?, archived_by = ?, updated_by = ? WHERE id = ?",
        (reason, by, by, resume_id),
    )
    conn.commit()


def permanent_delete(client: TestClient, resume_id: int, user: int = ADMIN):
    return client.post(f"/api/resumes/{resume_id}/permanent-delete", headers=as_user(user))


# ---------- 列表 ----------


def test_archived_list_only_archived(client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    active = add_resume(name="在職中")
    done = add_resume(name="已封存", status="面試中")
    archive(conn, done, "已婉拒")
    body = archived_list(client).json()
    assert body["total"] == 1
    item = body["items"][0]
    assert item["id"] == done
    assert item["status"] == "面試中"  # 封存前的狀態
    assert item["archive_reason"] == "已婉拒"
    assert item["archived_at"] == "2026-12-02T09:00:00+08:00"
    assert all(i["id"] != active for i in body["items"])


def test_main_list_unchanged_by_archived_fields(client: TestClient, add_resume: ResumeFactory) -> None:
    add_resume()
    item = client.get("/api/resumes", headers=as_user(ADMIN)).json()["items"][0]
    assert "archived_at" not in item and "archive_reason" not in item


def test_archived_list_recruiter_scope(client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    mine = add_resume(job_id=2)  # JOB_B，RECRUITER_B 負責
    theirs = add_resume()  # JOB_A
    archive(conn, mine)
    archive(conn, theirs)
    ids = [i["id"] for i in archived_list(client, RECRUITER_B).json()["items"]]
    assert ids == [mine]


def test_archived_list_manager_403(client: TestClient, add_resume: ResumeFactory) -> None:
    assert archived_list(client, MANAGER_A).status_code == 403


def test_archived_list_filter_and_sort(client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    a = add_resume(name="王小明", status="待篩選")
    b = add_resume(name="林佳慧", status="已錄取")
    archive(conn, a)
    archive(conn, b)
    body = archived_list(client, query="?status=已錄取").json()
    assert [i["id"] for i in body["items"]] == [b]
    body = archived_list(client, query="?sort=name&order=asc").json()
    assert [i["name"] for i in body["items"]] == ["林佳慧", "王小明"]


def test_archived_list_empty(client: TestClient) -> None:
    assert archived_list(client).json() == {"items": [], "total": 0, "page": 1, "page_size": 20}


# ---------- 永久刪除 ----------


def test_permanent_delete_requires_archived(client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    rid = add_resume()
    res = permanent_delete(client, rid)
    assert (res.status_code, res.json()["code"]) == (409, "NOT_ARCHIVED")
    assert conn.execute("SELECT 1 FROM resumes WHERE id = ?", (rid,)).fetchone() is not None


def test_permanent_delete_only_admin(client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    rid = add_resume()
    archive(conn, rid)
    assert permanent_delete(client, rid, RECRUITER_A).status_code == 403
    assert permanent_delete(client, rid, MANAGER_A).status_code == 403
    assert conn.execute("SELECT 1 FROM resumes WHERE id = ?", (rid,)).fetchone() is not None


def test_permanent_delete_removes_rows_and_logs(client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    rid = add_resume()
    conn.execute(
        "INSERT INTO emails (resume_id, sender, received_at, body_text) VALUES (?, 'a@x.test', '2026-12-01 10:00:00', 'hi')",
        (rid,),
    )
    conn.commit()
    archive(conn, rid)
    res = permanent_delete(client, rid)
    assert res.status_code == 200
    assert res.json() == {"id": rid, "deleted": True, "files_failed": 0}
    assert conn.execute("SELECT count(*) FROM resumes WHERE id = ?", (rid,)).fetchone()[0] == 0
    assert conn.execute("SELECT count(*) FROM emails WHERE resume_id = ?", (rid,)).fetchone()[0] == 0
    assert conn.execute("SELECT count(*) FROM status_history WHERE resume_id = ?", (rid,)).fetchone()[0] == 0
    actions = [r[0] for r in conn.execute("SELECT action FROM access_logs WHERE target_type='resume' AND target_id=?", (rid,))]
    assert actions == ["permanent_delete"]  # archive() 輔助函式直接寫資料表，不經過 API，所以沒有 archive 紀錄


def test_permanent_delete_removes_files(
    client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 檔案放在暫存的 data/ 底下，不碰真實資料
    monkeypatch.setattr(db, "ROOT", tmp_path)
    data = tmp_path / "data"
    (data / "raw").mkdir(parents=True)
    (data / "attachments").mkdir()
    eml = data / "raw" / "x.eml"
    pdf = data / "attachments" / "resume.pdf"
    eml.write_bytes(b"eml")
    pdf.write_bytes(b"pdf")
    rid = add_resume()
    cur = conn.execute(
        "INSERT INTO emails (resume_id, sender, received_at, raw_path) VALUES (?, 'a@x.test', '2026-12-01 10:00:00', 'raw/x.eml')",
        (rid,),
    )
    conn.execute(
        "INSERT INTO attachments (email_id, file_name, file_path) VALUES (?, 'resume.pdf', 'attachments/resume.pdf')",
        (cur.lastrowid,),
    )
    conn.commit()
    archive(conn, rid)
    res = permanent_delete(client, rid)
    assert res.json() == {"id": rid, "deleted": True, "files_failed": 0}
    assert not eml.exists()
    assert not pdf.exists()


def test_permanent_delete_skips_paths_outside_data(
    client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(db, "ROOT", tmp_path)
    (tmp_path / "data").mkdir()
    outside = tmp_path / "secret.txt"
    outside.write_text("keep")
    rid = add_resume()
    conn.execute(
        "INSERT INTO emails (resume_id, sender, received_at, raw_path) VALUES (?, 'a@x.test', '2026-12-01 10:00:00', ?)",
        (rid, str(outside)),
    )
    conn.commit()
    archive(conn, rid)
    res = permanent_delete(client, rid)
    assert res.json()["files_failed"] == 1
    assert outside.exists()  # 不在 data/ 底下，不刪


def test_permanent_delete_not_found_404(client: TestClient) -> None:
    assert permanent_delete(client, 9999).status_code == 404

