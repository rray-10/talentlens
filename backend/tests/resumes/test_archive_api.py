# 封存與還原 API：P04 單筆、P03 批次（US-12、US-13）
from __future__ import annotations

import sqlite3

from fastapi.testclient import TestClient

from .conftest import ADMIN, MANAGER_A, RECRUITER_A, RECRUITER_B, ResumeFactory, as_user


def archive(client: TestClient, resume_id: int, reason: str = "不符資格", user: int = ADMIN):
    return client.post(f"/api/resumes/{resume_id}/archive", json={"reason": reason}, headers=as_user(user))


def restore(client: TestClient, resume_id: int, user: int = ADMIN):
    return client.post(f"/api/resumes/{resume_id}/restore", headers=as_user(user))


def batch_archive(client: TestClient, ids: list[int], reason: str = "已婉拒", user: int = ADMIN):
    return client.post("/api/resumes/batch-archive", json={"ids": ids, "reason": reason}, headers=as_user(user))


def row_of(conn: sqlite3.Connection, resume_id: int) -> sqlite3.Row:
    conn.row_factory = sqlite3.Row
    return conn.execute("SELECT * FROM resumes WHERE id = ?", (resume_id,)).fetchone()


def actions_of(conn: sqlite3.Connection, resume_id: int) -> list[str]:
    return [
        r[0]
        for r in conn.execute(
            "SELECT action FROM access_logs WHERE target_type = 'resume' AND target_id = ? ORDER BY id",
            (resume_id,),
        )
    ]


# ---------- 單筆封存 ----------


def test_archive_sets_flag_and_logs(client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    rid = add_resume(status="面試中")
    res = archive(client, rid, "已婉拒", RECRUITER_A)
    assert res.status_code == 200
    assert res.json() == {"id": rid, "archived": True}
    r = row_of(conn, rid)
    assert r["archived_at"] is not None
    assert r["archive_reason"] == "已婉拒"
    assert r["archived_by"] == RECRUITER_A
    assert r["status"] == "面試中"  # 封存不改狀態
    assert actions_of(conn, rid) == ["archive"]


def test_archive_writes_status_history(client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    rid = add_resume(status="待篩選")
    archive(client, rid, "其他", RECRUITER_A)
    event = conn.execute(
        "SELECT event, operator_id, note FROM status_history WHERE resume_id = ? AND event = '封存'", (rid,)
    ).fetchone()
    assert tuple(event) == ("封存", RECRUITER_A, "其他")


def test_archive_invalid_reason_400(client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    rid = add_resume()
    res = archive(client, rid, "亂填")
    assert (res.status_code, res.json()["code"]) == (400, "INVALID_REASON")
    assert row_of(conn, rid)["archived_at"] is None


def test_archive_twice_409(client: TestClient, add_resume: ResumeFactory) -> None:
    rid = add_resume()
    assert archive(client, rid).status_code == 200
    res = archive(client, rid)
    assert (res.status_code, res.json()["code"]) == (409, "ALREADY_ARCHIVED")


def test_archive_manager_403(client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    rid = add_resume()
    res = archive(client, rid, user=MANAGER_A)
    assert res.status_code == 403
    assert row_of(conn, rid)["archived_at"] is None


def test_archive_out_of_scope_recruiter_403(client: TestClient, add_resume: ResumeFactory) -> None:
    rid = add_resume()  # 職缺 JOB_A，負責人是 RECRUITER_A
    assert archive(client, rid, user=RECRUITER_B).status_code == 403


def test_archive_not_found_404(client: TestClient) -> None:
    assert archive(client, 9999).status_code == 404


def test_archived_resume_leaves_list(client: TestClient, add_resume: ResumeFactory) -> None:
    rid = add_resume(name="封存測試")
    assert any(item["id"] == rid for item in client.get("/api/resumes", headers=as_user(ADMIN)).json()["items"])
    archive(client, rid)
    assert all(item["id"] != rid for item in client.get("/api/resumes", headers=as_user(ADMIN)).json()["items"])


def test_archived_resume_status_locked(client: TestClient, add_resume: ResumeFactory) -> None:
    rid = add_resume(status="待篩選")
    archive(client, rid)
    res = client.patch(f"/api/resumes/{rid}/status", json={"status": "未錄取"}, headers=as_user(ADMIN))
    assert (res.status_code, res.json()["code"]) == (409, "ARCHIVED")


# ---------- 還原 ----------


def test_restore_clears_flag_keeps_status(client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    rid = add_resume(status="面試中")
    archive(client, rid, "重複投遞", RECRUITER_A)
    res = restore(client, rid, RECRUITER_A)
    assert res.status_code == 200
    assert res.json() == {"id": rid, "archived": False}
    r = row_of(conn, rid)
    assert (r["archived_at"], r["archive_reason"], r["archived_by"]) == (None, None, None)
    assert r["status"] == "面試中"
    assert actions_of(conn, rid) == ["archive", "restore"]
    event = conn.execute(
        "SELECT operator_id, note FROM status_history WHERE resume_id = ? AND event = '還原'", (rid,)
    ).fetchone()
    assert tuple(event) == (RECRUITER_A, "重複投遞")


def test_restore_not_archived_409(client: TestClient, add_resume: ResumeFactory) -> None:
    rid = add_resume()
    res = restore(client, rid)
    assert (res.status_code, res.json()["code"]) == (409, "NOT_ARCHIVED")


def test_restored_resume_back_in_list_and_status_editable(client: TestClient, add_resume: ResumeFactory) -> None:
    rid = add_resume(status="待篩選")
    archive(client, rid)
    restore(client, rid)
    assert any(item["id"] == rid for item in client.get("/api/resumes", headers=as_user(ADMIN)).json()["items"])
    res = client.patch(f"/api/resumes/{rid}/status", json={"status": "未錄取"}, headers=as_user(ADMIN))
    assert res.status_code == 200


def test_restore_manager_403(client: TestClient, add_resume: ResumeFactory) -> None:
    rid = add_resume()
    archive(client, rid)
    assert restore(client, rid, MANAGER_A).status_code == 403


# ---------- 批次封存 ----------


def test_batch_archive_partial_failure(client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    ok1 = add_resume()
    ok2 = add_resume()
    already = add_resume()
    archive(client, already)
    res = batch_archive(client, [ok1, already, ok2], "不符資格")
    assert res.status_code == 200
    body = res.json()
    assert body["succeeded"] == [ok1, ok2]
    assert body["failed"] == [{"id": already, "code": "ALREADY_ARCHIVED", "message": "這份履歷已封存"}]
    assert row_of(conn, ok1)["archive_reason"] == "不符資格"
    assert actions_of(conn, ok1) == ["archive"]


def test_batch_archive_out_of_scope_reported_as_not_found(client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    mine = add_resume(job_id=2)  # JOB_B，RECRUITER_B 負責
    theirs = add_resume()  # JOB_A
    body = batch_archive(client, [mine, theirs], user=RECRUITER_B).json()
    assert body["succeeded"] == [mine]
    assert body["failed"] == [{"id": theirs, "code": "NOT_FOUND", "message": "找不到這份履歷或沒有權限"}]
    assert row_of(conn, theirs)["archived_at"] is None


def test_batch_archive_invalid_reason_400(client: TestClient, add_resume: ResumeFactory) -> None:
    rid = add_resume()
    res = batch_archive(client, [rid], "亂填")
    assert (res.status_code, res.json()["code"]) == (400, "INVALID_REASON")


def test_batch_archive_manager_403(client: TestClient, add_resume: ResumeFactory) -> None:
    rid = add_resume()
    assert batch_archive(client, [rid], user=MANAGER_A).status_code == 403
