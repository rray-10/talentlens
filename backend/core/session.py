# 伺服器端 Session（平台層，只有欣芮修改）
# Cookie 只放隨機 token；資料庫只存雜湊。閒置 30 分鐘即失效（以 last_seen_at 判斷）。
# 停用帳號、重設密碼由資料庫觸發器撤銷 Session，這裡不需另外處理。
import sqlite3
from datetime import timedelta
from typing import Optional

from backend.core import clock
from backend.core.access_log import log_access
from backend.core.errors import ApiError
from backend.core.security import hash_token, new_session_token

SESSION_COOKIE = "tl_session"
IDLE_TIMEOUT = timedelta(minutes=30)
# 已撤銷或已閒置超過此期間的 session 會被清除；保留一段時間，讓使用者仍能看到「閒置登出」等提示
SESSION_RETENTION = timedelta(days=7)


def purge_expired_sessions(conn: sqlite3.Connection) -> int:
    """刪除已撤銷超過保留期間、或最後活動超過保留期間的 session，回傳刪除筆數。"""
    cutoff = clock.fmt(clock.now() - SESSION_RETENTION)
    cursor = conn.execute(
        "DELETE FROM sessions WHERE (revoked_at IS NOT NULL AND revoked_at < ?) "
        "OR (revoked_at IS NULL AND last_seen_at < ?)",
        (cutoff, cutoff),
    )
    conn.commit()
    return cursor.rowcount


# 撤銷原因 → (錯誤碼, 訊息)。錯誤碼給前端決定提示文字，訊息是後備文字。
_REVOKED_ERRORS = {
    "閒置逾時": ("SESSION_IDLE_TIMEOUT", "閒置過久，已自動登出"),
    "重設密碼": ("SESSION_PASSWORD_RESET", "密碼已被重設，請使用新密碼重新登入"),
    "停用": ("SESSION_DISABLED", "此帳號已停用，請聯絡系統管理員"),
}


def _revoked_error(reason: Optional[str]) -> ApiError:
    code, message = _REVOKED_ERRORS.get(reason or "", ("UNAUTHORIZED", "請重新登入"))
    return ApiError(401, code, message)


def create_session(conn: sqlite3.Connection, user_id: int) -> str:
    token = new_session_token()
    now = clock.now_str()
    conn.execute(
        "INSERT INTO sessions (token_hash, user_id, created_at, last_seen_at) VALUES (?, ?, ?, ?)",
        (hash_token(token), user_id, now, now),
    )
    return token


def revoke_session(conn: sqlite3.Connection, token: str, reason: str) -> None:
    conn.execute(
        "UPDATE sessions SET revoked_at = ?, revoke_reason = ? "
        "WHERE token_hash = ? AND revoked_at IS NULL",
        (clock.now_str(), reason, hash_token(token)),
    )


def resolve_session(conn: sqlite3.Connection, token: str) -> int:
    """驗證 token 並回傳 user_id；同時更新最後活動時間。閒置逾時會撤銷並回 401。"""
    row = conn.execute(
        "SELECT id, user_id, last_seen_at, revoked_at, revoke_reason FROM sessions WHERE token_hash = ?",
        (hash_token(token),),
    ).fetchone()
    if row is None:
        raise ApiError(401, "UNAUTHORIZED", "請重新登入")
    if row["revoked_at"] is not None:
        # 依撤銷原因回傳不同錯誤碼，登入頁據此顯示對應提示
        raise _revoked_error(row["revoke_reason"])

    now = clock.now()
    if now - clock.parse(row["last_seen_at"]) > IDLE_TIMEOUT:
        conn.execute(
            "UPDATE sessions SET revoked_at = ?, revoke_reason = '閒置逾時' WHERE id = ?",
            (clock.fmt(now), row["id"]),
        )
        log_access(conn, "idle_logout", user_id=row["user_id"])
        conn.commit()
        raise _revoked_error("閒置逾時")

    conn.execute("UPDATE sessions SET last_seen_at = ? WHERE id = ?", (clock.fmt(now), row["id"]))
    conn.commit()
    return int(row["user_id"])
