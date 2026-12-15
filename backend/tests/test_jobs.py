from fastapi.testclient import TestClient

from backend.features.jobs.normalize import normalize_title
from backend.tests.conftest import PASSWORD, login


def test_normalize_title_rules():
    assert normalize_title("全職-Java後端工程師｜台北") == "java後端工程師"
    assert normalize_title("Java 後端工程師") == "java後端工程師"
    assert normalize_title("Ｊａｖａ後端工程師（台北）") == "java後端工程師"
    assert normalize_title("兼職客服專員") == "客服專員"
    assert normalize_title("徵 前端工程師") == "前端工程師"


def _client_for(app, email, password=PASSWORD):
    c = TestClient(app)
    assert login(c, email, password).status_code == 200
    return c


def _setup(make_user, conn):
    make_user("admin@example.com", role="admin")
    rec_a = make_user("rec-a@example.com", role="recruiter", name="招募甲")
    make_user("rec-b@example.com", role="recruiter", name="招募乙")
    mgr = make_user("mgr@example.com", role="manager", name="主管", department="研發部")
    dept = conn.execute("SELECT id FROM departments WHERE name = '研發部'").fetchone()[0]
    conn.commit()
    return {"rec_a": rec_a, "mgr": mgr, "dept": dept}


def _job_body(ids, title="Java 後端工程師", aliases=None):
    return {
        "title": title,
        "department_id": ids["dept"],
        "recruiter_id": ids["rec_a"],
        "hiring_manager_id": ids["mgr"],
        "aliases": aliases or [],
    }


def test_only_admin_can_use_job_admin_api(client, make_user, conn):
    ids = _setup(make_user, conn)
    rec = _client_for(client.app, "rec-a@example.com")

    assert rec.get("/api/admin/jobs").status_code == 403
    assert rec.post("/api/admin/jobs", json=_job_body(ids)).status_code == 403


def test_create_job_with_aliases_and_list(client, make_user, conn):
    ids = _setup(make_user, conn)
    admin = _client_for(client.app, "admin@example.com")

    created = admin.post(
        "/api/admin/jobs",
        json=_job_body(ids, aliases=[{"source": "104", "platform_title": "全職-Java後端工程師｜台北"}]),
    )
    assert created.status_code == 201
    job = created.json()["job"]
    assert job["department"] == "研發部"
    assert job["hiring_manager"] == "主管"
    assert job["aliases"][0]["platform_title"] == "全職-Java後端工程師｜台北"

    listed = admin.get("/api/admin/jobs").json()["items"]
    assert listed[0]["alias_count"] == 1


def test_job_validation_and_conflicts(client, make_user, conn):
    ids = _setup(make_user, conn)
    admin = _client_for(client.app, "admin@example.com")
    first = _job_body(ids, aliases=[{"source": "104", "platform_title": "Java 後端工程師"}])
    assert admin.post("/api/admin/jobs", json=first).status_code == 201

    dup = admin.post("/api/admin/jobs", json=_job_body(ids))
    assert dup.status_code == 409
    assert dup.json()["code"] == "TITLE_EXISTS"

    wrong_team = admin.post("/api/admin/jobs", json={**_job_body(ids, title="B"), "department_id": 999})
    assert wrong_team.json()["code"] == "DEPARTMENT_INVALID"

    bad_recruiter = admin.post("/api/admin/jobs", json={**_job_body(ids, title="D"), "recruiter_id": ids["mgr"]})
    assert bad_recruiter.json()["code"] == "RECRUITER_INVALID"

    bad_manager = admin.post("/api/admin/jobs", json={**_job_body(ids, title="E"), "hiring_manager_id": ids["rec_a"]})
    assert bad_manager.json()["code"] == "MANAGER_INVALID"

    alias_taken = admin.post(
        "/api/admin/jobs",
        json=_job_body(ids, title="F", aliases=[{"source": "104", "platform_title": "Java 後端工程師"}]),
    )
    assert alias_taken.status_code == 409
    assert alias_taken.json()["code"] == "ALIAS_CONFLICT"


def test_recruiter_change_takes_effect_immediately(client, make_user, conn):
    ids = _setup(make_user, conn)
    admin = _client_for(client.app, "admin@example.com")
    job = admin.post("/api/admin/jobs", json=_job_body(ids)).json()["job"]
    rec_b = conn.execute("SELECT id FROM users WHERE email = 'rec-b@example.com'").fetchone()[0]

    updated = admin.patch(f"/api/admin/jobs/{job['id']}", json={"recruiter_id": rec_b})
    assert updated.status_code == 200
    assert updated.json()["job"]["recruiter_id"] == rec_b

    from backend.core.permissions import can_access_resume
    from backend.core.deps import CurrentUser

    conn.execute(
        "INSERT INTO resumes (job_id, received_at) VALUES (?, '2026-12-07 10:00:00')", (job["id"],)
    )
    rid = conn.execute("SELECT MAX(id) FROM resumes").fetchone()[0]
    conn.commit()
    assert can_access_resume(conn, CurrentUser(id=ids["rec_a"], name="a", role="recruiter", department=None), rid) is False
    assert can_access_resume(conn, CurrentUser(id=rec_b, name="b", role="recruiter", department=None), rid) is True


def test_close_and_reopen_keeps_resumes(client, make_user, conn):
    ids = _setup(make_user, conn)
    admin = _client_for(client.app, "admin@example.com")
    job = admin.post("/api/admin/jobs", json=_job_body(ids)).json()["job"]

    closed = admin.post(f"/api/admin/jobs/{job['id']}/close").json()["job"]
    assert closed["is_open"] is False
    reopened = admin.post(f"/api/admin/jobs/{job['id']}/open").json()["job"]
    assert reopened["is_open"] is True


def test_alias_change_rematches_pending_resumes(client, make_user, conn):
    ids = _setup(make_user, conn)
    admin = _client_for(client.app, "admin@example.com")
    job = admin.post("/api/admin/jobs", json=_job_body(ids)).json()["job"]
    # 個人信件的原文與職缺名稱不同，但正規化後相同
    conn.execute(
        "INSERT INTO resumes (job_id, received_at, source, platform_title) VALUES (NULL, '2026-12-07 10:00:00', '自行投遞', 'Java後端工程師')"
    )
    pending_id = conn.execute("SELECT MAX(id) FROM resumes").fetchone()[0]
    conn.commit()

    saved = admin.patch(
        f"/api/admin/jobs/{job['id']}",
        json={"aliases": [{"source": "104", "platform_title": "全職-Java後端工程師｜台北"}]},
    )
    assert saved.status_code == 200
    assert saved.json()["job"]["rematched"] == 1
    assert conn.execute("SELECT job_id FROM resumes WHERE id = ?", (pending_id,)).fetchone()[0] == job["id"]


def test_pending_queue_visible_to_hr_only(client, make_user, conn):
    ids = _setup(make_user, conn)
    conn.execute("INSERT INTO resumes (job_id, received_at, name) VALUES (NULL, '2026-12-07 10:00:00', '待指派')")
    conn.commit()
    rec = _client_for(client.app, "rec-a@example.com")
    mgr = _client_for(TestClient(client.app).app, "mgr@example.com")

    queue = rec.get("/api/pending-assignments").json()
    assert queue["total"] == 1
    assert queue["items"][0]["name"] == "待指派"
    assert mgr.get("/api/pending-assignments").status_code == 403


def test_recruiter_assigns_pending_resume_and_history_is_written(client, make_user, conn):
    ids = _setup(make_user, conn)
    admin = _client_for(client.app, "admin@example.com")
    job = admin.post("/api/admin/jobs", json=_job_body(ids)).json()["job"]
    conn.execute("INSERT INTO resumes (job_id, received_at, name) VALUES (NULL, '2026-12-07 10:00:00', '待指派')")
    rid = conn.execute("SELECT MAX(id) FROM resumes").fetchone()[0]
    conn.commit()

    rec = _client_for(TestClient(client.app).app, "rec-a@example.com")
    response = rec.post(f"/api/resumes/{rid}/assign-job", json={"job_id": job["id"]})
    assert response.status_code == 200
    assert response.json()["changed"] is True
    assert conn.execute("SELECT job_id FROM resumes WHERE id = ?", (rid,)).fetchone()[0] == job["id"]
    events = [r[0] for r in conn.execute(
        "SELECT event FROM status_history WHERE resume_id = ? ORDER BY id", (rid,)
    ).fetchall()]
    assert "指派" in events


def test_assign_remember_alias_then_later_matches(client, make_user, conn):
    ids = _setup(make_user, conn)
    admin = _client_for(client.app, "admin@example.com")
    job = admin.post("/api/admin/jobs", json=_job_body(ids)).json()["job"]
    conn.execute(
        "INSERT INTO resumes (job_id, received_at, source, platform_title) VALUES (NULL, '2026-12-07 10:00:00', '小雞上工', '程式設計師')"
    )
    rid = conn.execute("SELECT MAX(id) FROM resumes").fetchone()[0]
    conn.commit()

    rec = _client_for(TestClient(client.app).app, "rec-a@example.com")
    response = rec.post(f"/api/resumes/{rid}/assign-job", json={"job_id": job["id"], "remember_alias": True})
    assert response.status_code == 200
    aliases = conn.execute("SELECT platform_title FROM job_aliases WHERE job_id = ?", (job["id"],)).fetchall()
    assert [a[0] for a in aliases] == ["程式設計師"]


def test_assign_rejects_archived_and_invisible_and_manager(client, make_user, conn):
    ids = _setup(make_user, conn)
    admin = _client_for(client.app, "admin@example.com")
    job = admin.post("/api/admin/jobs", json=_job_body(ids)).json()["job"]
    other = admin.post("/api/admin/jobs", json=_job_body(ids, title="另一職缺")).json()["job"]
    conn.execute(
        "INSERT INTO resumes (job_id, received_at, match_result, closed_at, close_reason, closed_by, "
        "pre_close_match_result) VALUES (NULL, '2026-12-07 10:00:00', '不符合', '2026-12-07 11:00:00', '其他', ?, '不符合')", (ids["rec_a"],)
    )
    archived_id = conn.execute("SELECT MAX(id) FROM resumes").fetchone()[0]
    conn.execute(
        "INSERT INTO resumes (job_id, received_at) VALUES (?, '2026-12-07 10:00:00')", (other["id"],)
    )
    owned_by_other = conn.execute("SELECT MAX(id) FROM resumes").fetchone()[0]
    conn.commit()

    rec_a = _client_for(TestClient(client.app).app, "rec-a@example.com")
    assert rec_a.post(f"/api/resumes/{archived_id}/assign-job", json={"job_id": job["id"]}).json()["code"] == "RESUME_CLOSED"

    # 招募甲負責 job，看不到 other（屬於別人的職缺）→ 不能動它
    rec_b_job = admin.post("/api/admin/jobs", json={**_job_body(ids, title="乙的職缺"), "recruiter_id": conn.execute("SELECT id FROM users WHERE email = 'rec-b@example.com'").fetchone()[0]}).json()["job"]
    conn.execute("UPDATE resumes SET job_id = ? WHERE id = ?", (rec_b_job["id"], owned_by_other))
    conn.commit()
    assert rec_a.post(f"/api/resumes/{owned_by_other}/assign-job", json={"job_id": job["id"]}).status_code == 403

    mgr = _client_for(TestClient(client.app).app, "mgr@example.com")
    assert mgr.post(f"/api/resumes/{archived_id}/assign-job", json={"job_id": job["id"]}).status_code == 403


def test_alias_conflict_on_remember(client, make_user, conn):
    ids = _setup(make_user, conn)
    admin = _client_for(client.app, "admin@example.com")
    job_a = admin.post(
        "/api/admin/jobs",
        json=_job_body(ids, aliases=[{"source": "小雞上工", "platform_title": "服務員"}]),
    ).json()["job"]
    job_b = admin.post("/api/admin/jobs", json=_job_body(ids, title="乙")).json()["job"]
    conn.execute(
        "INSERT INTO resumes (job_id, received_at, source, platform_title) VALUES (NULL, '2026-12-07 10:00:00', '小雞上工', '服務員')"
    )
    rid = conn.execute("SELECT MAX(id) FROM resumes").fetchone()[0]
    conn.commit()

    rec = _client_for(TestClient(client.app).app, "rec-a@example.com")
    response = rec.post(f"/api/resumes/{rid}/assign-job", json={"job_id": job_b["id"], "remember_alias": True})
    assert response.status_code == 409
    assert response.json()["code"] == "ALIAS_CONFLICT"
    # 失敗時不寫入任何變更
    assert conn.execute("SELECT job_id FROM resumes WHERE id = ?", (rid,)).fetchone()[0] is None
    assert job_a["id"] != job_b["id"]


def test_reassign_to_job_where_same_person_applied_merges(client, make_user, conn):
    """改派：同一人在目標職缺已有履歷 → 併入既有履歷，待指派那筆移除（與匯入相同的規則）。"""
    ids = _setup(make_user, conn)
    admin = _client_for(client.app, "admin@example.com")
    job = admin.post("/api/admin/jobs", json=_job_body(ids, title="改派目標")).json()["job"]
    conn.execute(
        "INSERT INTO resumes (job_id, received_at, name, email, match_result) "
        "VALUES (?, '2026-12-01 10:00:00', '甲', 'same@example.com', '待確認')",
        (job["id"],),
    )
    existing = conn.execute("SELECT MAX(id) FROM resumes").fetchone()[0]
    conn.execute(
        "INSERT INTO resumes (job_id, received_at, name, email, match_result) "
        "VALUES (NULL, '2026-12-02 10:00:00', '甲', 'same@example.com', '待確認')"
    )
    pending = conn.execute("SELECT MAX(id) FROM resumes").fetchone()[0]
    conn.execute(
        "INSERT INTO emails (resume_id, kind, sender, received_at) VALUES (?, '應徵', 'same@example.com', '2026-12-02 10:00:00')",
        (pending,),
    )
    conn.commit()

    rec = _client_for(client.app, "rec-a@example.com")
    res = rec.post(f"/api/resumes/{pending}/assign-job", json={"job_id": job["id"]})
    assert res.status_code == 200
    assert res.json()["resume_id"] == existing and res.json()["merged_from"] == pending
    assert conn.execute("SELECT COUNT(*) FROM resumes WHERE id = ?", (pending,)).fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM emails WHERE resume_id = ?", (existing,)).fetchone()[0] == 1
