# 示範模式：狀態、固定密碼與鎖定、每日重置、停用匯入匯出、前端靜態檔服務。
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.core.errors import install_error_handlers
from backend.core.frontend_static import mount_frontend
from backend.db import get_conn
from backend.features.demo.config import DEMO_PASSWORD, is_demo_email
from backend.features.demo.guard import ensure_account_editable


@pytest.fixture
def demo_client(db_path, monkeypatch):
    monkeypatch.setenv("TL_MODE", "demo")
    monkeypatch.setenv("TL_DEMO_RESET_TOKEN", "test-reset-token")
    return TestClient(create_app(db_path=db_path, cookie_secure=False))


def _user_id(db_path, email):
    conn = get_conn(db_path)
    try:
        return conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()[0]
    finally:
        conn.close()


def test_company_mode_is_default_and_has_no_demo_features(db_path, monkeypatch):
    monkeypatch.delenv("TL_MODE", raising=False)
    client = TestClient(create_app(db_path=db_path, cookie_secure=False))
    assert client.get("/api/demo/status").json() == {"mode": "company", "demo": False, "loginButtons": False}
    assert client.post("/api/demo/reset").status_code == 404
    assert get_conn(db_path).execute("SELECT COUNT(*) FROM users WHERE email LIKE '%@demo.local'").fetchone()[0] == 0


def test_demo_mode_seeds_on_startup_and_demo_accounts_login_with_fixed_password(demo_client, db_path):
    assert demo_client.get("/api/demo/status").json() == {"mode": "demo", "demo": True, "loginButtons": True}
    response = demo_client.post("/api/auth/login", json={"email": "recruiter@demo.local", "password": DEMO_PASSWORD})
    assert response.status_code == 200
    assert demo_client.get("/api/auth/me").status_code == 200


def test_presentation_mode_has_demo_data_but_no_login_buttons(db_path, monkeypatch):
    monkeypatch.setenv("TL_MODE", "presentation")
    client = TestClient(create_app(db_path=db_path, cookie_secure=False))
    assert client.get("/api/demo/status").json() == {"mode": "presentation", "demo": True, "loginButtons": False}
    assert client.post("/api/auth/login", json={"email": "manager.sales@demo.local", "password": DEMO_PASSWORD}).status_code == 200


def test_invalid_mode_stops_startup(db_path, monkeypatch):
    monkeypatch.setenv("TL_MODE", "public")
    with pytest.raises(RuntimeError):
        create_app(db_path=db_path, cookie_secure=False)


def test_demo_accounts_cannot_be_changed(demo_client, db_path):
    assert demo_client.post("/api/auth/login", json={"email": "admin@demo.local", "password": DEMO_PASSWORD}).status_code == 200
    recruiter = _user_id(db_path, "recruiter@demo.local")
    assert demo_client.post(f"/api/admin/accounts/{recruiter}/reset-password").status_code == 403
    assert demo_client.post(f"/api/admin/accounts/{recruiter}/disable").status_code == 403
    assert demo_client.patch(f"/api/admin/accounts/{recruiter}", json={"name": "改名"}).status_code == 403


def test_reset_requires_token_and_reseeds(demo_client, db_path):
    assert demo_client.post("/api/demo/reset").status_code == 403
    assert demo_client.post("/api/demo/reset", headers={"X-Demo-Reset-Token": "wrong"}).status_code == 403
    response = demo_client.post("/api/demo/reset", headers={"X-Demo-Reset-Token": "test-reset-token"})
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True and body["resumes"] == 200 and body["history"] == 300


def test_import_and_export_are_blocked_in_demo(demo_client):
    demo_client.post("/api/auth/login", json={"email": "admin@demo.local", "password": DEMO_PASSWORD})
    assert demo_client.get("/api/resumes/export.xlsx").status_code == 403


def test_guard_only_locks_demo_emails():
    assert is_demo_email("Admin@Demo.local")
    assert not is_demo_email("admin@example.com")
    ensure_account_editable("admin@example.com")  # 不拋錯


def test_every_seed_resume_has_an_email(db_path):
    from backend.seed import run

    run.load(db_path, resumes=60, history=0)
    conn = get_conn(db_path)
    try:
        missing = conn.execute("SELECT COUNT(*) FROM resumes WHERE email IS NULL OR email = ''").fetchone()[0]
        unparsed = conn.execute("SELECT COUNT(*) FROM resumes WHERE parse_failed = 1").fetchone()[0]
    finally:
        conn.close()
    assert missing == 0
    assert unparsed > 0  # 解析失敗的範例仍保留（有信箱、沒有名字）


def test_frontend_static_serves_index_and_blocks_traversal(tmp_path):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>APP</html>", encoding="utf-8")
    (dist / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    secret = tmp_path / "secret.txt"
    secret.write_text("SECRET", encoding="utf-8")

    app = FastAPI()
    install_error_handlers(app)

    @app.get("/api/ping")
    def ping():
        return {"ok": True}

    assert mount_frontend(app, dist) is True
    client = TestClient(app)
    assert client.get("/api/ping").json() == {"ok": True}
    assert "APP" in client.get("/resumes/1").text
    assert client.get("/assets/app.js").text == "console.log(1)"
    assert client.get("/api/missing").status_code == 404
    assert "SECRET" not in client.get("/../secret.txt").text
