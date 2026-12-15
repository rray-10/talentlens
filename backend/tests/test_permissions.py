from fastapi import Depends

from backend.core.deps import CurrentUser, require_role
from backend.core.permissions import can_access_resume, resume_scope
from backend.tests.conftest import PASSWORD, login


def _visible(conn, user: CurrentUser) -> list:
    condition, params = resume_scope(user)
    rows = conn.execute(f"SELECT r.id FROM resumes r WHERE {condition} ORDER BY r.id", params).fetchall()
    return [row[0] for row in rows]


def _as(user_id: int, role: str, department=None) -> CurrentUser:
    return CurrentUser(id=user_id, name="t", role=role, department=department)


def _seed(conn, make_user):
    admin = make_user("admin@example.com", role="admin")
    rec_a = make_user("rec-a@example.com", role="recruiter")
    rec_b = make_user("rec-b@example.com", role="recruiter")
    manager = make_user("mgr@example.com", role="manager")
    job_a = conn.execute(
        "INSERT INTO jobs (title, department_id, recruiter_id, hiring_manager_id) "
        "VALUES (?, (SELECT id FROM departments WHERE name = '研發部'), ?, ?)", ("Java 後端", rec_a, manager)
    ).lastrowid
    job_b = conn.execute(
        "INSERT INTO jobs (title, department_id, recruiter_id, hiring_manager_id) "
        "VALUES (?, (SELECT id FROM departments WHERE name = '研發部'), ?, ?)", ("前端", rec_b, manager)
    ).lastrowid
    r1 = conn.execute("INSERT INTO resumes (job_id, received_at) VALUES (?, ?)", (job_a, "2026-12-01 09:00:00")).lastrowid
    r2 = conn.execute("INSERT INTO resumes (job_id, received_at) VALUES (?, ?)", (job_b, "2026-12-01 10:00:00")).lastrowid
    r3 = conn.execute("INSERT INTO resumes (job_id, received_at) VALUES (NULL, ?)", ("2026-12-01 11:00:00",)).lastrowid
    # 成功轉寄給 manager 的只有 r1；失敗的 r2 不可見
    conn.execute(
        "INSERT INTO forwards (batch_id, resume_id, sender_id, recipient_id, subject, result) "
        "VALUES ('b1', ?, ?, ?, '推薦', '成功')",
        (r1, rec_a, manager),
    )
    conn.execute(
        "INSERT INTO forwards (batch_id, resume_id, sender_id, recipient_id, subject, result, error_message) "
        "VALUES ('b2', ?, ?, ?, '推薦', '失敗', '寄送失敗')",
        (r2, rec_b, manager),
    )
    conn.commit()
    return {
        "admin": admin, "rec_a": rec_a, "rec_b": rec_b, "manager": manager,
        "job_a": job_a, "job_b": job_b, "r1": r1, "r2": r2, "r3": r3,
    }


def test_admin_sees_all_including_unclassified(conn, make_user):
    s = _seed(conn, make_user)
    assert _visible(conn, _as(s["admin"], "admin")) == [s["r1"], s["r2"], s["r3"]]


def test_recruiter_sees_only_own_jobs_and_not_unclassified(conn, make_user):
    s = _seed(conn, make_user)
    assert _visible(conn, _as(s["rec_a"], "recruiter")) == [s["r1"]]
    assert _visible(conn, _as(s["rec_b"], "recruiter")) == [s["r2"]]
    assert can_access_resume(conn, _as(s["rec_a"], "recruiter"), s["r3"]) is False


def test_manager_sees_resumes_of_jobs_where_they_are_hiring_manager(conn, make_user):
    s = _seed(conn, make_user)
    manager = _as(s["manager"], "manager", "研發部")
    # 兩個職缺的用人主管都是 manager，因此 r1、r2 可見；未分類的 r3 不可見
    assert _visible(conn, manager) == [s["r1"], s["r2"]]
    assert can_access_resume(conn, manager, s["r3"]) is False


def test_manager_loses_access_when_replaced_as_hiring_manager(conn, make_user):
    s = _seed(conn, make_user)
    other = make_user("mgr2@example.com", role="manager")
    conn.execute("UPDATE jobs SET hiring_manager_id = ? WHERE id = ?", (other, s["job_a"]))
    conn.commit()
    assert can_access_resume(conn, _as(s["manager"], "manager", "研發部"), s["r1"]) is False
    assert can_access_resume(conn, _as(other, "manager", "研發部"), s["r1"]) is True


def test_reassigning_job_takes_effect_without_relogin(conn, make_user):
    s = _seed(conn, make_user)
    assert can_access_resume(conn, _as(s["rec_a"], "recruiter"), s["r1"]) is True

    conn.execute("UPDATE jobs SET recruiter_id = ? WHERE id = ?", (s["rec_b"], s["job_a"]))
    conn.commit()

    assert can_access_resume(conn, _as(s["rec_a"], "recruiter"), s["r1"]) is False
    assert can_access_resume(conn, _as(s["rec_b"], "recruiter"), s["r1"]) is True


def test_unknown_role_gets_no_rows(conn, make_user):
    s = _seed(conn, make_user)
    assert _visible(conn, _as(s["admin"], "guest")) == []


def test_role_guard_returns_403_for_wrong_role(app, client, make_user):
    make_user("admin@example.com", role="admin")
    make_user("rec@example.com", role="recruiter")

    @app.get("/api/test/admin-only")
    def admin_only(user: CurrentUser = Depends(require_role("admin"))):
        return {"ok": True, "user": user.role}

    login(client, "rec@example.com")
    denied = client.get("/api/test/admin-only")
    assert denied.status_code == 403
    assert denied.json() == {"code": "FORBIDDEN", "message": "你沒有權限執行此操作"}

    client.cookies.clear()
    login(client, "admin@example.com", PASSWORD)
    assert client.get("/api/test/admin-only").status_code == 200
