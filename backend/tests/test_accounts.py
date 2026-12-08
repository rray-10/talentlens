from backend.features.accounts import seed as seed_module
from backend.features.accounts import service
from backend.tests.conftest import PASSWORD, login


def _admin_client(client, make_user):
    make_user("admin@example.com", role="admin")
    response = login(client, "admin@example.com")
    assert response.status_code == 200
    return client


def test_only_admin_can_use_account_api(client, make_user):
    make_user("rec@example.com", role="recruiter")
    login(client, "rec@example.com")

    assert client.get("/api/admin/accounts").status_code == 403
    assert client.post("/api/admin/accounts", json={"name": "a", "email": "x@example.com", "role": "recruiter"}).status_code == 403


def test_anonymous_gets_401(client):
    assert client.get("/api/admin/accounts").status_code == 401


def test_create_returns_random_password_once_and_no_store(client, make_user):
    _admin_client(client, make_user)

    response = client.post(
        "/api/admin/accounts",
        json={"name": "王小明", "email": "  New.Recruiter@Example.com ", "role": "recruiter"},
    )

    assert response.status_code == 201
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["user"]["email"] == "new.recruiter@example.com"
    password = body["initial_password"]
    assert len(password) >= 12
    assert any(c.isalpha() for c in password) and any(c.isdigit() for c in password)

    # 之後的列表不再回傳密碼或雜湊
    listed = client.get("/api/admin/accounts").json()
    assert "password" not in str(listed).lower()
    assert password not in str(listed)


def test_new_account_can_log_in_with_initial_password(client, make_user, dept_id):
    _admin_client(client, make_user)
    created = client.post(
        "/api/admin/accounts",
        json={"name": "李主管", "email": "mgr@example.com", "role": "manager", "department_id": dept_id("研發部")},
    ).json()

    client.cookies.clear()
    assert login(client, "mgr@example.com", created["initial_password"]).status_code == 200


def test_email_must_be_unique_case_insensitive(client, make_user):
    _admin_client(client, make_user)
    payload = {"name": "甲", "email": "dup@example.com", "role": "recruiter"}
    assert client.post("/api/admin/accounts", json=payload).status_code == 201

    again = client.post("/api/admin/accounts", json={**payload, "email": "DUP@example.com"})
    assert again.status_code == 409
    assert again.json()["message"] == "此 Email 已有帳號"


def test_manager_requires_department_and_others_store_null(client, make_user, dept_id):
    _admin_client(client, make_user)

    missing = client.post("/api/admin/accounts", json={"name": "主管", "email": "m@example.com", "role": "manager"})
    assert missing.status_code == 400

    rec = client.post(
        "/api/admin/accounts",
        json={"name": "招募", "email": "r@example.com", "role": "recruiter", "department_id": dept_id("人資部")},
    )
    assert rec.json()["user"]["department"] is None


def test_update_role_and_department(client, make_user, dept_id):
    _admin_client(client, make_user)
    created = client.post("/api/admin/accounts", json={"name": "甲", "email": "u@example.com", "role": "recruiter"}).json()
    user_id = created["user"]["id"]

    response = client.patch(f"/api/admin/accounts/{user_id}", json={"role": "manager", "department_id": dept_id("營運部")})

    assert response.status_code == 200
    assert response.json()["user"]["role"] == "manager"
    assert response.json()["user"]["department"] == "營運部"


def test_cannot_change_role_of_recruiter_with_jobs(client, make_user, conn, dept_id):
    _admin_client(client, make_user)
    created = client.post("/api/admin/accounts", json={"name": "甲", "email": "r@example.com", "role": "recruiter"}).json()
    hiring_manager = make_user("hm-jobs@example.com", role="manager")
    conn.execute(
        "INSERT INTO jobs (title, department_id, recruiter_id, hiring_manager_id) "
        "VALUES ('Java', (SELECT id FROM departments WHERE name = '研發部'), ?, ?)",
        (created["user"]["id"], hiring_manager),
    )
    conn.commit()

    response = client.patch(f"/api/admin/accounts/{created['user']['id']}", json={"role": "manager", "department_id": dept_id("研發部")})
    assert response.status_code == 409
    assert response.json()["code"] == "RECRUITER_HAS_JOBS"

    disabled = client.post(f"/api/admin/accounts/{created['user']['id']}/disable")
    assert disabled.status_code == 409
    assert disabled.json()["code"] == "RECRUITER_HAS_JOBS"


def test_cannot_disable_self_or_last_admin(client, make_user, conn):
    admin = _admin_client(client, make_user)
    admin_id = conn.execute("SELECT id FROM users WHERE email = 'admin@example.com'").fetchone()[0]

    self_disable = admin.post(f"/api/admin/accounts/{admin_id}/disable")
    assert self_disable.status_code == 409
    assert self_disable.json()["code"] == "CANNOT_DISABLE_SELF"

    # 另一位管理員停用唯一管理員之外的情況：只剩一位管理員時，不能讓他降級
    other = client.post("/api/admin/accounts", json={"name": "乙", "email": "a2@example.com", "role": "admin"}).json()
    assert admin.post(f"/api/admin/accounts/{other['user']['id']}/disable").status_code == 200
    demote = admin.patch(f"/api/admin/accounts/{admin_id}", json={"role": "recruiter"})
    assert demote.status_code == 409
    assert demote.json()["code"] == "LAST_ADMIN"


def test_disable_revokes_sessions_and_enable_restores_login(client, make_user, dept_id):
    admin = _admin_client(client, make_user)
    created = admin.post("/api/admin/accounts", json={"name": "乙", "email": "b@example.com", "role": "manager", "department_id": dept_id("研發部")}).json()
    user_id = created["user"]["id"]

    # 以新帳號登入另一個 client
    from fastapi.testclient import TestClient

    other_client = TestClient(client.app)
    assert login(other_client, "b@example.com", created["initial_password"]).status_code == 200
    assert other_client.get("/api/auth/me").status_code == 200

    assert admin.post(f"/api/admin/accounts/{user_id}/disable").status_code == 200
    assert other_client.get("/api/auth/me").status_code == 401
    assert login(other_client, "b@example.com", created["initial_password"]).status_code == 401

    assert admin.post(f"/api/admin/accounts/{user_id}/enable").json()["user"]["is_active"] is True
    assert login(other_client, "b@example.com", created["initial_password"]).status_code == 200


def test_reset_password_issues_new_password_revokes_sessions_and_unlocks(client, make_user, conn):
    admin = _admin_client(client, make_user)
    created = admin.post("/api/admin/accounts", json={"name": "丙", "email": "c@example.com", "role": "recruiter"}).json()
    user_id = created["user"]["id"]
    old_password = created["initial_password"]

    from fastapi.testclient import TestClient

    other_client = TestClient(client.app)
    assert login(other_client, "c@example.com", old_password).status_code == 200

    # 讓帳號被鎖定
    for _ in range(5):
        login(TestClient(client.app), "c@example.com", "Wrong-password-99")

    reset = admin.post(f"/api/admin/accounts/{user_id}/reset-password")
    assert reset.status_code == 200
    assert reset.headers["cache-control"] == "no-store"
    new_password = reset.json()["initial_password"]
    assert new_password != old_password

    assert other_client.get("/api/auth/me").status_code == 401
    fresh = TestClient(client.app)
    assert login(fresh, "c@example.com", old_password).status_code == 401
    assert login(fresh, "c@example.com", new_password).status_code == 200


def test_unlock_clears_lock(client, make_user):
    admin = _admin_client(client, make_user)
    created = admin.post("/api/admin/accounts", json={"name": "丁", "email": "d@example.com", "role": "recruiter"}).json()
    from fastapi.testclient import TestClient

    for _ in range(5):
        login(TestClient(client.app), "d@example.com", "Wrong-password-99")
    assert login(TestClient(client.app), "d@example.com", created["initial_password"]).status_code == 423

    listed = {item["email"]: item for item in admin.get("/api/admin/accounts").json()["items"]}
    assert listed["d@example.com"]["is_locked"] is True

    assert admin.post(f"/api/admin/accounts/{created['user']['id']}/unlock").status_code == 200
    assert login(TestClient(client.app), "d@example.com", created["initial_password"]).status_code == 200


def test_account_actions_are_logged(client, make_user, conn):
    admin = _admin_client(client, make_user)
    created = admin.post("/api/admin/accounts", json={"name": "戊", "email": "e@example.com", "role": "recruiter"}).json()
    uid = created["user"]["id"]
    admin.patch(f"/api/admin/accounts/{uid}", json={"name": "戊改"})
    admin.post(f"/api/admin/accounts/{uid}/disable")
    admin.post(f"/api/admin/accounts/{uid}/reset-password")

    actions = [row[0] for row in conn.execute(
        "SELECT action FROM access_logs WHERE target_type = 'account' AND target_id = ? ORDER BY id", (uid,)
    ).fetchall()]
    assert actions == ["account_create", "account_update", "account_disable", "password_reset"]


def test_password_is_never_logged_in_access_logs(client, make_user, conn):
    admin = _admin_client(client, make_user)
    created = admin.post("/api/admin/accounts", json={"name": "己", "email": "f@example.com", "role": "recruiter"}).json()
    rows = conn.execute("SELECT * FROM access_logs").fetchall()
    dump = " ".join(str(tuple(row)) for row in rows)
    assert created["initial_password"] not in dump


def test_seed_creates_admin_and_optional_demo_accounts(db_path):
    issued = seed_module.seed("系統管理員", "root@example.com", demo=True, path=db_path)

    roles = [role for _, role, _ in issued]
    assert roles == ["admin", "recruiter", "manager"]
    assert all(len(password) >= 12 for _, _, password in issued)


def test_service_rejects_bad_input(conn):
    import pytest
    from backend.core.errors import ApiError

    with pytest.raises(ApiError) as too_long:
        service.create_account(conn, None, "x" * 51, "a@example.com", "recruiter", None)
    assert too_long.value.status_code == 400

    with pytest.raises(ApiError):
        service.create_account(conn, None, "甲", "not-an-email", "recruiter", None)
    with pytest.raises(ApiError):
        service.create_account(conn, None, "甲", "a@example.com", "superuser", None)


def test_password_reset_session_gets_specific_code(client, make_user):
    admin = _admin_client(client, make_user)
    created = admin.post("/api/admin/accounts", json={"name": "庚", "email": "g@example.com", "role": "recruiter"}).json()
    from fastapi.testclient import TestClient

    victim = TestClient(client.app)
    assert login(victim, "g@example.com", created["initial_password"]).status_code == 200
    admin.post(f"/api/admin/accounts/{created['user']['id']}/reset-password")

    response = victim.get("/api/auth/me")
    assert response.status_code == 401
    assert response.json()["code"] == "SESSION_PASSWORD_RESET"


def test_disabled_session_gets_specific_code(client, make_user):
    admin = _admin_client(client, make_user)
    created = admin.post("/api/admin/accounts", json={"name": "辛", "email": "h@example.com", "role": "recruiter"}).json()
    from fastapi.testclient import TestClient

    victim = TestClient(client.app)
    login(victim, "h@example.com", created["initial_password"])
    admin.post(f"/api/admin/accounts/{created['user']['id']}/disable")

    response = victim.get("/api/auth/me")
    assert response.json()["code"] == "SESSION_DISABLED"


def test_department_must_come_from_fixed_list(client, make_user):
    _admin_client(client, make_user)

    bad = client.post(
        "/api/admin/accounts",
        json={"name": "壬", "email": "m2@example.com", "role": "manager", "department_id": 999999},
    )
    assert bad.status_code == 400
    assert bad.json()["code"] == "DEPARTMENT_INVALID"


def test_department_trigger_blocks_invalid_value_at_database_level(conn, make_user):
    import sqlite3
    import pytest

    make_user("x@example.com", role="admin")
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO users (name, email, password_hash, role, department_id) VALUES ('x', 'y@example.com', 'h', 'manager', 999999)"
        )


def test_department_list_and_manager_lookup_permissions(client, make_user):
    make_user("rec@example.com", role="recruiter")
    make_user("mgr@example.com", role="manager", department="研發部")
    make_user("admin@example.com", role="admin")

    login(client, "mgr@example.com")
    assert client.get("/api/lookup/departments").status_code == 200
    assert client.get("/api/lookup/managers").status_code == 403

    client.cookies.clear()
    login(client, "rec@example.com")
    managers = client.get("/api/lookup/managers").json()["items"]
    assert [m["name"] for m in managers] == ["測試使用者"]
    assert managers[0]["department"] == "研發部"


def test_disabled_manager_disappears_from_forward_list(client, make_user, dept_id):
    admin = _admin_client(client, make_user)
    created = admin.post(
        "/api/admin/accounts",
        json={"name": "癸", "email": "n@example.com", "role": "manager", "department_id": dept_id("營運部")},
    ).json()
    make_user("rec@example.com", role="recruiter")

    client.cookies.clear()
    login(client, "rec@example.com")
    assert any(m["id"] == created["user"]["id"] for m in client.get("/api/lookup/managers").json()["items"])

    client.cookies.clear()
    login(client, "admin@example.com")
    client.post(f"/api/admin/accounts/{created['user']['id']}/disable")

    client.cookies.clear()
    login(client, "rec@example.com")
    assert all(m["id"] != created["user"]["id"] for m in client.get("/api/lookup/managers").json()["items"])


def test_manager_who_is_hiring_manager_cannot_be_disabled(client, make_user, conn):
    admin = _admin_client(client, make_user)
    created = admin.post(
        "/api/admin/accounts",
        json={"name": "子", "email": "hm@example.com", "role": "manager", "department_id": 1},
    ).json()
    recruiter = make_user("rec-hm@example.com", role="recruiter")
    conn.execute(
        "INSERT INTO jobs (title, department_id, recruiter_id, hiring_manager_id) VALUES ('測試職缺', 1, ?, ?)",
        (recruiter, created["user"]["id"]),
    )
    conn.commit()

    response = admin.post(f"/api/admin/accounts/{created['user']['id']}/disable")
    assert response.status_code == 409
    assert response.json()["code"] == "HIRING_MANAGER_HAS_JOBS"


def test_emergency_reset_password_replaces_password_and_logs_out(client, make_user, db_path):
    from backend.features.accounts import seed as seed_module
    from fastapi.testclient import TestClient

    make_user("emerg@example.com", role="admin")
    victim = TestClient(client.app)
    assert login(victim, "emerg@example.com").status_code == 200

    email, new_password = seed_module.emergency_reset_password("emerg@example.com", path=db_path)
    assert email == "emerg@example.com"
    assert victim.get("/api/auth/me").status_code == 401

    fresh = TestClient(client.app)
    assert login(fresh, "emerg@example.com", PASSWORD).status_code == 401
    assert login(fresh, "emerg@example.com", new_password).status_code == 200


def test_emergency_reset_rejects_unknown_account_and_missing_db(db_path, tmp_path):
    from backend.features.accounts import seed as seed_module
    import pytest

    from backend.db import init_db

    init_db(db_path)
    with pytest.raises(ValueError):
        seed_module.emergency_reset_password("nobody@example.com", path=db_path)
    with pytest.raises(FileNotFoundError):
        seed_module.emergency_reset_password("x@example.com", path=tmp_path / "none.db")
