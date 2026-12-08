import sqlite3

import pytest

from backend.features.auth import service
from backend.tests.conftest import PASSWORD, login


def test_login_sets_http_only_cookie_and_me_returns_user(client, make_user):
    make_user("admin@example.com", role="admin", name="管理員")

    response = login(client, "  Admin@Example.com ")

    assert response.status_code == 200
    assert response.json()["user"]["role"] == "admin"
    assert "tl_session=" in response.headers["set-cookie"]
    assert "httponly" in response.headers["set-cookie"].lower()
    assert "password" not in response.text.lower()

    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["user"]["name"] == "管理員"


def test_wrong_password_and_unknown_email_return_same_message(client, make_user):
    make_user("recruiter@example.com", role="recruiter")

    wrong_password = login(client, "recruiter@example.com", "Wrong-password-99")
    unknown_email = login(client, "nobody@example.com", "Wrong-password-99")

    assert wrong_password.status_code == 401
    assert unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()
    assert wrong_password.json()["code"] == "INVALID_CREDENTIALS"
    assert wrong_password.json()["message"] == "帳號或密碼錯誤"


def test_account_locks_after_five_failures_even_with_correct_password(client, make_user):
    make_user("recruiter@example.com", role="recruiter")

    for _ in range(4):
        assert login(client, "recruiter@example.com", "Wrong-password-99").status_code == 401

    fifth = login(client, "recruiter@example.com", "Wrong-password-99")
    assert fifth.status_code == 423
    assert fifth.json()["code"] == "ACCOUNT_LOCKED"

    # 鎖定期間即使密碼正確也拒絕
    correct = login(client, "recruiter@example.com", PASSWORD)
    assert correct.status_code == 423


def test_account_unlocks_after_fifteen_minutes(client, make_user, fake_clock):
    make_user("recruiter@example.com", role="recruiter")
    for _ in range(5):
        login(client, "recruiter@example.com", "Wrong-password-99")

    fake_clock.advance(minutes=14)
    assert login(client, "recruiter@example.com", PASSWORD).status_code == 423

    fake_clock.advance(minutes=2)
    assert login(client, "recruiter@example.com", PASSWORD).status_code == 200


def test_successful_login_resets_failure_count(client, make_user, conn):
    make_user("recruiter@example.com", role="recruiter")
    for _ in range(3):
        login(client, "recruiter@example.com", "Wrong-password-99")

    assert login(client, "recruiter@example.com", PASSWORD).status_code == 200
    count = conn.execute("SELECT failed_login_count FROM users WHERE email = ?", ("recruiter@example.com",)).fetchone()[0]
    assert count == 0

    # 重新計算：再錯 4 次仍不會鎖定
    for _ in range(4):
        assert login(client, "recruiter@example.com", "Wrong-password-99").status_code == 401


def test_deactivated_account_gets_generic_error_even_with_correct_password(client, make_user, conn):
    make_user("manager@example.com", role="manager")
    conn.execute("UPDATE users SET is_active = 0 WHERE email = ?", ("manager@example.com",))
    conn.commit()

    response = login(client, "manager@example.com", PASSWORD)

    assert response.status_code == 401
    assert response.json()["message"] == "帳號或密碼錯誤"


def test_ip_limit_blocks_after_twenty_failures_in_ten_minutes(client, make_user, fake_clock):
    make_user("recruiter@example.com", role="recruiter")
    for index in range(service.IP_MAX_FAILURES):
        assert login(client, f"nobody{index}@example.com", "Wrong-password-99").status_code == 401

    blocked = login(client, "recruiter@example.com", PASSWORD)
    assert blocked.status_code == 429
    assert blocked.json()["code"] == "LOGIN_RATE_LIMITED"

    fake_clock.advance(minutes=11)
    assert login(client, "recruiter@example.com", PASSWORD).status_code == 200


def test_logout_revokes_session_and_clears_cookie(client, make_user):
    make_user("manager@example.com", role="manager")
    login(client, "manager@example.com")

    response = client.post("/api/auth/logout")
    assert response.status_code == 204
    assert "tl_session" in response.headers["set-cookie"]

    after = client.get("/api/auth/me")
    assert after.status_code == 401
    assert after.json()["code"] == "UNAUTHORIZED"


def test_idle_session_expires_after_thirty_minutes(client, make_user, fake_clock, conn):
    make_user("manager@example.com", role="manager")
    login(client, "manager@example.com")

    fake_clock.advance(minutes=31)
    idle = client.get("/api/auth/me")
    assert idle.status_code == 401
    assert idle.json()["code"] == "SESSION_IDLE_TIMEOUT"
    assert idle.json()["message"] == "閒置過久，已自動登出"

    # 撤銷後再次請求仍保留閒置原因，登入頁才能顯示正確提示
    again = client.get("/api/auth/me")
    assert again.json()["code"] == "SESSION_IDLE_TIMEOUT"

    action = conn.execute("SELECT action FROM access_logs ORDER BY id DESC LIMIT 1").fetchone()[0]
    assert action == "idle_logout"


def test_activity_keeps_session_alive(client, make_user, fake_clock):
    make_user("manager@example.com", role="manager")
    login(client, "manager@example.com")

    for _ in range(3):
        fake_clock.advance(minutes=25)
        assert client.get("/api/auth/me").status_code == 200


def test_deactivating_user_revokes_existing_session(client, make_user, conn):
    make_user("manager@example.com", role="manager")
    login(client, "manager@example.com")
    assert client.get("/api/auth/me").status_code == 200

    conn.execute("UPDATE users SET is_active = 0 WHERE email = ?", ("manager@example.com",))
    conn.commit()

    assert client.get("/api/auth/me").status_code == 401


def test_successful_login_and_failure_are_logged_with_ip(client, make_user, conn):
    make_user("manager@example.com", role="manager")
    login(client, "manager@example.com", "Wrong-password-99")
    login(client, "manager@example.com", PASSWORD)

    rows = conn.execute(
        "SELECT action, user_id, ip FROM access_logs ORDER BY id"
    ).fetchall()
    actions = [row["action"] for row in rows]
    assert actions == ["login_failed", "login_success"]
    assert all(row["user_id"] is not None for row in rows)
    assert all(row["ip"] for row in rows)


def test_access_log_cannot_be_updated_or_deleted(client, make_user, conn):
    make_user("manager@example.com", role="manager")
    login(client, "manager@example.com")

    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("UPDATE access_logs SET action = 'logout'")
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("DELETE FROM access_logs")


def test_password_longer_than_72_bytes_is_rejected_not_crashed(client, make_user):
    make_user("manager@example.com", role="manager")

    response = login(client, "manager@example.com", "a1" * 40)

    assert response.status_code == 401


def test_form_post_is_rejected_by_json_only_body(client):
    response = client.post(
        "/api/auth/login",
        data={"email": "a@example.com", "password": "x"},
    )

    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"
