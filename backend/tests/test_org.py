from fastapi.testclient import TestClient

from backend.tests.conftest import login


def _admin(client, make_user):
    make_user("admin@example.com", role="admin")
    c = TestClient(client.app)
    assert login(c, "admin@example.com").status_code == 200
    return c


def _dept(conn, name):
    return conn.execute("SELECT id FROM departments WHERE name = ?", (name,)).fetchone()[0]


def test_only_admin_manages_teams(client, make_user):
    make_user("rec@example.com", role="recruiter")
    rec = TestClient(client.app)
    login(rec, "rec@example.com")
    assert rec.get("/api/admin/teams").status_code == 403
    assert rec.post("/api/admin/teams", json={"name": "後端組", "department_id": 1}).status_code == 403


def test_create_rename_and_duplicate_check(client, make_user, conn):
    admin = _admin(client, make_user)
    rd = _dept(conn, "研發部")

    created = admin.post("/api/admin/teams", json={"name": " 後端組 ", "department_id": rd})
    assert created.status_code == 201
    team = created.json()["team"]
    assert team["name"] == "後端組"
    assert team["department"] == "研發部"

    dup = admin.post("/api/admin/teams", json={"name": "後端組", "department_id": rd})
    assert dup.status_code == 409
    assert dup.json()["code"] == "TEAM_EXISTS"

    # 同名可以出現在不同部門
    ops = _dept(conn, "營運部")
    assert admin.post("/api/admin/teams", json={"name": "後端組", "department_id": ops}).status_code == 201

    renamed = admin.patch(f"/api/admin/teams/{team['id']}", json={"name": "後端工程組"})
    assert renamed.json()["team"]["name"] == "後端工程組"


def test_department_change_blocked_when_team_in_use(client, make_user, conn):
    admin = _admin(client, make_user)
    rd = _dept(conn, "研發部")
    ops = _dept(conn, "營運部")
    team = admin.post("/api/admin/teams", json={"name": "前端組", "department_id": rd}).json()["team"]

    make_user("mgr@example.com", role="manager", department="研發部")
    mgr_id = conn.execute("SELECT id FROM users WHERE email = 'mgr@example.com'").fetchone()[0]
    conn.execute("UPDATE users SET team_id = ? WHERE id = ?", (team["id"], mgr_id))
    conn.commit()

    blocked = admin.patch(f"/api/admin/teams/{team['id']}", json={"department_id": ops})
    assert blocked.status_code == 409
    assert blocked.json()["code"] == "TEAM_IN_USE"


def test_disable_hides_team_from_lookup_and_enable_restores(client, make_user, conn):
    admin = _admin(client, make_user)
    rd = _dept(conn, "研發部")
    team = admin.post("/api/admin/teams", json={"name": "設計組", "department_id": rd}).json()["team"]

    admin.post(f"/api/admin/teams/{team['id']}/disable")
    assert team["id"] not in [t["id"] for t in admin.get("/api/lookup/teams").json()["items"]]

    admin.post(f"/api/admin/teams/{team['id']}/enable")
    assert team["id"] in [t["id"] for t in admin.get("/api/lookup/teams").json()["items"]]


def test_recruiter_can_read_job_options_but_not_admin_job_api(client, make_user, conn):
    admin = _admin(client, make_user)
    rec_id = make_user("rec2@example.com", role="recruiter")
    mgr_id = make_user("mgr2@example.com", role="manager", department="研發部")
    rd = _dept(conn, "研發部")
    conn.execute(
        "INSERT INTO jobs (title, department_id, recruiter_id, hiring_manager_id) VALUES ('X職缺', ?, ?, ?)",
        (rd, rec_id, mgr_id),
    )
    conn.commit()

    rec = TestClient(client.app)
    login(rec, "rec2@example.com")
    options = rec.get("/api/lookup/jobs").json()["items"]
    assert [o["title"] for o in options] == ["X職缺"]
    assert "alias_count" not in options[0]
    assert rec.get("/api/admin/jobs").status_code == 403

    mgr = TestClient(client.app)
    login(mgr, "mgr2@example.com")
    assert mgr.get("/api/lookup/jobs").status_code == 403
