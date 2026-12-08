from fastapi.testclient import TestClient

from backend.app import create_app


def test_quick_login_route_is_absent_when_turned_off(db_path, monkeypatch):
    monkeypatch.setenv("TL_DEV_QUICK_LOGIN", "0")
    client = TestClient(create_app(db_path=db_path, cookie_secure=False))
    assert client.post("/api/dev/quick-login/admin").status_code == 404


def test_quick_login_sets_session_by_default(db_path, monkeypatch):
    monkeypatch.delenv("TL_DEV_QUICK_LOGIN", raising=False)
    client = TestClient(create_app(db_path=db_path, cookie_secure=False))

    from backend.features.accounts import service
    from backend.db import get_conn
    conn = get_conn(db_path)
    service.create_account(conn, None, "測試管理員", "admin@example.com", "admin", None)
    conn.close()

    response = client.post("/api/dev/quick-login/admin")
    assert response.status_code == 200
    assert response.json()["user"]["role"] == "admin"
    assert "tl_session=" in response.headers["set-cookie"]
    assert client.get("/api/auth/me").status_code == 200


def test_quick_login_rejects_unknown_role_and_missing_account(db_path, monkeypatch):
    monkeypatch.delenv("TL_DEV_QUICK_LOGIN", raising=False)
    client = TestClient(create_app(db_path=db_path, cookie_secure=False))
    assert client.post("/api/dev/quick-login/guest").status_code == 404
    response = client.post("/api/dev/quick-login/recruiter")
    assert response.status_code == 404
    assert response.json()["code"] == "NOT_FOUND"
