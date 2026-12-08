# 狀態變更 API：P04 單筆、P03 批次（US-09）
from __future__ import annotations

import sqlite3

from fastapi.testclient import TestClient

from .conftest import ADMIN, JOB_B, MANAGER_A, RECRUITER_A, ResumeFactory, as_user


def patch_status(client: TestClient, resume_id: int, status: str, user: int = ADMIN):
    return client.patch(f"/api/resumes/{resume_id}/status", json={"status": status}, headers=as_user(user))


def status_of(conn: sqlite3.Connection, resume_id: int) -> str:
    return conn.execute("SELECT status FROM resumes WHERE id = ?", (resume_id,)).fetchone()[0]


# ---------- 單筆 ----------


def test_change_status_success(client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    rid = add_resume(status="已轉寄主管")
    res = patch_status(client, rid, "面試中", RECRUITER_A)
    assert res.status_code == 200
    assert res.json() == {"id": rid, "status": "面試中", "next_statuses": ["已錄取", "未錄取"]}
    operator = conn.execute(
        "SELECT operator_id FROM status_history WHERE resume_id = ? AND event = '狀態變更'", (rid,)
    ).fetchone()[0]
    assert operator == RECRUITER_A


def test_closed_status_has_no_next(client: TestClient, add_resume: ResumeFactory) -> None:
    rid = add_resume(status="面試中")
    assert patch_status(client, rid, "已錄取").json()["next_statuses"] == []


def test_illegal_transition_400(client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    rid = add_resume(status="待篩選")
    res = patch_status(client, rid, "面試中")
    assert res.status_code == 400
    assert res.json() == {"code": "INVALID_TRANSITION", "message": "「待篩選」不能變更為「面試中」"}
    assert status_of(conn, rid) == "待篩選"


def test_forwarded_status_cannot_be_set_manually(client: TestClient, add_resume: ResumeFactory) -> None:
    rid = add_resume(status="待篩選")
    res = patch_status(client, rid, "已轉寄主管")
    assert (res.status_code, res.json()["code"]) == (400, "FORWARD_ONLY")


def test_archived_409(client: TestClient, add_resume: ResumeFactory) -> None:
    rid = add_resume(archived_at="2026-12-02 10:00:00", archive_reason="其他", archived_by=ADMIN)
    res = patch_status(client, rid, "未錄取")
    assert (res.status_code, res.json()["code"]) == (409, "ARCHIVED")


def test_not_found_404(client: TestClient) -> None:
    res = patch_status(client, 999, "未錄取")
    assert (res.status_code, res.json()["code"]) == (404, "NOT_FOUND")


def test_manager_is_read_only(client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory, forward) -> None:
    rid = add_resume(status="已轉寄主管")
    forward(rid, MANAGER_A)
    res = patch_status(client, rid, "面試中", MANAGER_A)
    assert res.status_code == 403
    assert res.json() == {"code": "FORBIDDEN", "message": "你沒有權限執行此操作"}
    assert status_of(conn, rid) == "已轉寄主管"


def test_recruiter_cannot_change_other_jobs(client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    rid = add_resume(job_id=JOB_B, status="待篩選")
    assert patch_status(client, rid, "未錄取", RECRUITER_A).status_code == 403
    assert status_of(conn, rid) == "待篩選"


def test_requires_login(client: TestClient, add_resume: ResumeFactory) -> None:
    rid = add_resume()
    assert client.patch(f"/api/resumes/{rid}/status", json={"status": "未錄取"}).status_code == 401


# ---------- 批次 ----------


def test_batch_partial_failure(client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory) -> None:
    ok1 = add_resume(status="已轉寄主管")
    ok2 = add_resume(status="面試中")
    closed = add_resume(status="已錄取")
    other_job = add_resume(job_id=JOB_B, status="面試中")
    res = client.post(
        "/api/resumes/batch-status",
        json={"ids": [ok1, ok2, closed, other_job, ok1, 999], "status": "未錄取"},
        headers=as_user(RECRUITER_A),
    )
    assert res.status_code == 200
    body = res.json()
    assert body["succeeded"] == [ok1, ok2]
    assert [(f["id"], f["code"]) for f in body["failed"]] == [
        (closed, "INVALID_TRANSITION"),
        (other_job, "NOT_FOUND"),  # 別人職缺不透露存在與否
        (999, "NOT_FOUND"),
    ]
    assert [status_of(conn, i) for i in (ok1, ok2, closed, other_job)] == ["未錄取", "未錄取", "已錄取", "面試中"]


def test_batch_manager_403(client: TestClient, add_resume: ResumeFactory) -> None:
    rid = add_resume()
    res = client.post(
        "/api/resumes/batch-status", json={"ids": [rid], "status": "未錄取"}, headers=as_user(MANAGER_A)
    )
    assert res.status_code == 403


def test_batch_validation(client: TestClient) -> None:
    for body in ({"ids": [], "status": "未錄取"}, {"ids": list(range(1, 102)), "status": "未錄取"}, {"ids": [1]}):
        res = client.post("/api/resumes/batch-status", json=body, headers=as_user(ADMIN))
        assert (res.status_code, res.json()["code"]) == (400, "VALIDATION_ERROR"), body


def test_batch_forward_only_and_archived(
    client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory
) -> None:
    pending = add_resume(status="待篩選")
    archived = add_resume(status="待篩選")
    conn.execute(
        "UPDATE resumes SET archived_at = '2026-12-01 10:00:00', archive_reason = '其他', archived_by = ? WHERE id = ?", (ADMIN, archived)
    )
    conn.commit()
    # 「已轉寄主管」不能批次手動設定
    res = client.post(
        "/api/resumes/batch-status", json={"ids": [pending], "status": "已轉寄主管"}, headers=as_user(ADMIN)
    )
    assert [(f["id"], f["code"]) for f in res.json()["failed"]] == [(pending, "FORWARD_ONLY")]
    # 已封存的履歷不能變更，其他筆照常成功
    res = client.post(
        "/api/resumes/batch-status", json={"ids": [archived, pending], "status": "未錄取"}, headers=as_user(ADMIN)
    )
    body = res.json()
    assert body["succeeded"] == [pending]
    assert [(f["id"], f["code"]) for f in body["failed"]] == [(archived, "ARCHIVED")]
    assert [status_of(conn, i) for i in (pending, archived)] == ["未錄取", "待篩選"]
