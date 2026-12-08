# 登入服務：帳密驗證、登入鎖定、IP 限制（依 ARCHITECTURE.md 第 17.1 節）
import sqlite3
from dataclasses import dataclass
from datetime import timedelta
from typing import Optional

from backend.core import clock, security
from backend.core.access_log import log_access
from backend.core.errors import ApiError
from backend.core.session import create_session

# 帳號鎖定
ACCOUNT_MAX_FAILURES = 5
ACCOUNT_LOCK_DURATION = timedelta(minutes=15)
# 同一 IP 限制：10 分鐘內失敗達 20 次，超過期間暫停登入（直到視窗內次數低於門檻）
IP_WINDOW = timedelta(minutes=10)
IP_MAX_FAILURES = 20

INVALID_CREDENTIALS_MESSAGE = "帳號或密碼錯誤"
ACCOUNT_LOCKED_MESSAGE = "登入失敗次數過多，請 15 分鐘後再試"
IP_BLOCKED_MESSAGE = "登入嘗試過於頻繁，請稍後再試"


@dataclass(frozen=True)
class LoginResult:
    token: str
    user_id: int
    name: str
    role: str
    department: Optional[str]


def _ip_blocked(conn: sqlite3.Connection, ip: Optional[str]) -> bool:
    if ip is None:
        return False
    since = clock.fmt(clock.now() - IP_WINDOW)
    count = conn.execute(
        "SELECT COUNT(*) FROM access_logs WHERE ip = ? AND action = 'login_failed' AND occurred_at >= ?",
        (ip, since),
    ).fetchone()[0]
    return count >= IP_MAX_FAILURES


def _is_locked(locked_until: Optional[str]) -> bool:
    return locked_until is not None and clock.parse(locked_until) > clock.now()


def login(conn: sqlite3.Connection, email: str, password: str, ip: Optional[str]) -> LoginResult:
    if _ip_blocked(conn, ip):
        # 被 IP 限制時不寫入 login_failed，避免無限延長限制
        raise ApiError(429, "LOGIN_RATE_LIMITED", IP_BLOCKED_MESSAGE)

    normalized = email.strip().lower()
    row = conn.execute(
        "SELECT u.id, u.name, u.role, d.name AS department, u.password_hash, u.is_active, "
        "u.failed_login_count, u.locked_until "
        "FROM users u LEFT JOIN departments d ON d.id = u.department_id WHERE u.email = ?",
        (normalized,),
    ).fetchone()

    if row is None:
        security.verify_dummy(password)
        log_access(conn, "login_failed", ip=ip)
        conn.commit()
        raise ApiError(401, "INVALID_CREDENTIALS", INVALID_CREDENTIALS_MESSAGE)

    user_id = row["id"]

    if _is_locked(row["locked_until"]):
        # 鎖定期間即使密碼正確也拒絕，並計入 IP 限制
        log_access(conn, "login_failed", user_id=user_id, ip=ip)
        conn.commit()
        raise ApiError(423, "ACCOUNT_LOCKED", ACCOUNT_LOCKED_MESSAGE)

    password_ok = security.verify_password(password, row["password_hash"])
    if password_ok and row["is_active"] == 1:
        conn.execute(
            "UPDATE users SET failed_login_count = 0, locked_until = NULL, last_login_at = ? WHERE id = ?",
            (clock.now_str(), user_id),
        )
        token = create_session(conn, user_id)
        log_access(conn, "login_success", user_id=user_id, ip=ip)
        conn.commit()
        return LoginResult(
            token=token,
            user_id=user_id,
            name=row["name"],
            role=row["role"],
            department=row["department"],
        )

    # 密碼錯誤或帳號停用：一律計為失敗，訊息相同，不透露原因
    failures = int(row["failed_login_count"]) + 1
    if failures >= ACCOUNT_MAX_FAILURES:
        locked_until = clock.fmt(clock.now() + ACCOUNT_LOCK_DURATION)
        conn.execute(
            "UPDATE users SET failed_login_count = 0, locked_until = ? WHERE id = ?",
            (locked_until, user_id),
        )
        log_access(conn, "login_failed", user_id=user_id, ip=ip)
        log_access(conn, "login_locked", user_id=user_id, ip=ip)
        conn.commit()
        raise ApiError(423, "ACCOUNT_LOCKED", ACCOUNT_LOCKED_MESSAGE)

    conn.execute("UPDATE users SET failed_login_count = ? WHERE id = ?", (failures, user_id))
    log_access(conn, "login_failed", user_id=user_id, ip=ip)
    conn.commit()
    raise ApiError(401, "INVALID_CREDENTIALS", INVALID_CREDENTIALS_MESSAGE)
