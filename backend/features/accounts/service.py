# 帳號管理服務（P06）：新增、編輯、停用、啟用、重設密碼、解除鎖定（負責人：欣芮）
# 規則見 ARCHITECTURE.md 第 6、17 節。資料庫觸發器是最後防線，這裡先檢查並回傳清楚的錯誤。
import re
import sqlite3
from typing import Any, Dict, Optional

from backend.core import clock
from backend.core.access_log import log_access
from backend.core.errors import ApiError
from backend.core.security import generate_password, hash_password

ROLES = ("admin", "recruiter", "manager")
EMAIL_PATTERN = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
MAX_NAME = 50
MAX_EMAIL = 254

# 帳號查詢：部門以 JOIN 取得名稱，資料庫只存 department_id（外鍵）
SELECT_ACCOUNT = (
    "SELECT u.id, u.name, u.email, u.role, d.name AS department, u.department_id, "
    "u.is_active, u.last_login_at, u.locked_until "
    "FROM users u LEFT JOIN departments d ON d.id = u.department_id"
)


def _validation(message: str) -> ApiError:
    return ApiError(400, "VALIDATION_ERROR", message)


def _clean_text(value: Any, field: str, max_length: int) -> str:
    text = str(value or "").strip()
    if text == "":
        raise _validation(f"{field}為必填")
    if len(text) > max_length:
        raise _validation(f"{field}最多 {max_length} 字")
    return text


def normalize_email(raw: Any) -> str:
    email = str(raw or "").strip().lower()
    if email == "" or len(email) > MAX_EMAIL or EMAIL_PATTERN.match(email) is None:
        raise _validation("Email 格式不正確")
    return email


def _validate_role(role: Any) -> str:
    if role not in ROLES:
        raise _validation("角色不正確")
    return role


def _resolve_department(conn: sqlite3.Connection, role: str, department_id: Any) -> Optional[int]:
    """部門只有用人主管需要，且必填，必須是啟用中的部門；其他角色一律存 NULL。"""
    if role != "manager":
        return None
    if department_id is None or isinstance(department_id, bool) or not isinstance(department_id, int):
        raise _validation("請選擇部門")
    row = conn.execute("SELECT 1 FROM departments WHERE id = ? AND is_active = 1", (department_id,)).fetchone()
    if row is None:
        raise ApiError(400, "DEPARTMENT_INVALID", "請從部門清單中選擇")
    return department_id


def list_departments(conn: sqlite3.Connection) -> list:
    rows = conn.execute("SELECT id, name FROM departments WHERE is_active = 1 ORDER BY id").fetchall()
    return [{"id": row["id"], "name": row["name"]} for row in rows]


def list_active_managers(conn: sqlite3.Connection) -> list:
    """用人主管（啟用中）；給轉寄收件人勾選清單用。停用的主管不會出現。"""
    rows = conn.execute(
        "SELECT u.id, u.name, d.name AS department FROM users u "
        "LEFT JOIN departments d ON d.id = u.department_id "
        "WHERE u.role = 'manager' AND u.is_active = 1 ORDER BY d.name, u.name"
    ).fetchall()
    return [{"id": row["id"], "name": row["name"], "department": row["department"]} for row in rows]


def _public(row: sqlite3.Row) -> Dict[str, Any]:
    locked_until = row["locked_until"]
    is_locked = locked_until is not None and clock.parse(locked_until) > clock.now()
    return {
        "id": row["id"],
        "name": row["name"],
        "email": row["email"],
        "role": row["role"],
        "department": row["department"],
        "department_id": row["department_id"],
        "is_active": bool(row["is_active"]),
        "is_locked": is_locked,
        "last_login_at": row["last_login_at"],
    }


def _get_row(conn: sqlite3.Connection, user_id: int) -> sqlite3.Row:
    row = conn.execute(f"{SELECT_ACCOUNT} WHERE u.id = ?", (user_id,)).fetchone()
    if row is None:
        raise ApiError(404, "NOT_FOUND", "找不到此帳號")
    return row


def _ensure_email_free(conn: sqlite3.Connection, email: str, exclude_id: Optional[int] = None) -> None:
    row = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
    if row is not None and row["id"] != exclude_id:
        raise ApiError(409, "EMAIL_EXISTS", "此 Email 已有帳號")


def _active_admin_count(conn: sqlite3.Connection, exclude_id: Optional[int] = None) -> int:
    return conn.execute(
        "SELECT COUNT(*) FROM users WHERE role = 'admin' AND is_active = 1 AND id IS NOT ?",
        (exclude_id,),
    ).fetchone()[0]


def _has_jobs(conn: sqlite3.Connection, user_id: int) -> bool:
    return conn.execute("SELECT 1 FROM jobs WHERE recruiter_id = ?", (user_id,)).fetchone() is not None


def _is_hiring_manager(conn: sqlite3.Connection, user_id: int) -> bool:
    return conn.execute("SELECT 1 FROM jobs WHERE hiring_manager_id = ?", (user_id,)).fetchone() is not None


def _check_leaving_role_or_deactivating(conn: sqlite3.Connection, row: sqlite3.Row) -> None:
    """仍負責職缺的招募專員不可停用或改角色；至少保留一位啟用中的系統管理員。"""
    if row["role"] == "recruiter" and _has_jobs(conn, row["id"]):
        raise ApiError(409, "RECRUITER_HAS_JOBS", "此帳號仍負責職缺，請先到「職缺與負責人」更換負責人")
    if row["role"] == "manager" and _is_hiring_manager(conn, row["id"]):
        raise ApiError(409, "HIRING_MANAGER_HAS_JOBS", "此主管仍是職缺的用人主管，請先到「職缺與負責人」更換用人主管")
    if row["role"] == "admin" and row["is_active"] == 1 and _active_admin_count(conn, row["id"]) == 0:
        raise ApiError(409, "LAST_ADMIN", "系統至少要保留 1 位啟用中的系統管理員")


def list_accounts(conn: sqlite3.Connection) -> list:
    rows = conn.execute(f"{SELECT_ACCOUNT} ORDER BY u.id").fetchall()
    return [_public(row) for row in rows]


def create_account(
    conn: sqlite3.Connection,
    actor_id: Optional[int],
    name: Any,
    email: Any,
    role: Any,
    department_id: Any,
) -> Dict[str, Any]:
    clean_name = _clean_text(name, "姓名", MAX_NAME)
    clean_email = normalize_email(email)
    clean_role = _validate_role(role)
    clean_department_id = _resolve_department(conn, clean_role, department_id)
    _ensure_email_free(conn, clean_email)

    password = generate_password()
    try:
        cursor = conn.execute(
            "INSERT INTO users (name, email, password_hash, role, department_id, is_active) VALUES (?, ?, ?, ?, ?, 1)",
            (clean_name, clean_email, hash_password(password), clean_role, clean_department_id),
        )
    except sqlite3.IntegrityError:
        conn.rollback()
        raise ApiError(409, "EMAIL_EXISTS", "此 Email 已有帳號")

    user_id = cursor.lastrowid
    log_access(conn, "account_create", user_id=actor_id, target_type="account", target_id=user_id)
    conn.commit()
    return {"user": _public(_get_row(conn, user_id)), "initial_password": password}


def update_account(conn: sqlite3.Connection, actor_id: int, user_id: int, changes: Dict[str, Any]) -> Dict[str, Any]:
    row = _get_row(conn, user_id)

    name = _clean_text(changes["name"], "姓名", MAX_NAME) if "name" in changes else row["name"]
    email = normalize_email(changes["email"]) if "email" in changes else row["email"]
    role = _validate_role(changes["role"]) if "role" in changes else row["role"]

    if email != row["email"]:
        _ensure_email_free(conn, email, exclude_id=user_id)

    if role != row["role"]:
        _check_leaving_role_or_deactivating(conn, row)

    if "department_id" in changes:
        department_id = _resolve_department(conn, role, changes["department_id"])
    else:
        department_id = _resolve_department(conn, role, row["department_id"])

    conn.execute(
        "UPDATE users SET name = ?, email = ?, role = ?, department_id = ? WHERE id = ?",
        (name, email, role, department_id, user_id),
    )
    log_access(conn, "account_update", user_id=actor_id, target_type="account", target_id=user_id)
    conn.commit()
    return _public(_get_row(conn, user_id))


def set_active(conn: sqlite3.Connection, actor_id: int, user_id: int, active: bool) -> Dict[str, Any]:
    row = _get_row(conn, user_id)
    if not active:
        if user_id == actor_id:
            raise ApiError(409, "CANNOT_DISABLE_SELF", "不能停用自己的帳號")
        if row["is_active"] == 1:
            _check_leaving_role_or_deactivating(conn, row)
    # 停用時資料庫觸發器會撤銷該帳號所有 Session
    conn.execute("UPDATE users SET is_active = ? WHERE id = ?", (1 if active else 0, user_id))
    action = "account_update" if active else "account_disable"
    log_access(conn, action, user_id=actor_id, target_type="account", target_id=user_id)
    conn.commit()
    return _public(_get_row(conn, user_id))


def reset_password(conn: sqlite3.Connection, actor_id: Optional[int], user_id: int) -> Dict[str, Any]:
    _get_row(conn, user_id)
    password = generate_password()
    # 改密碼時觸發器會撤銷該帳號所有 Session；同時解除鎖定
    conn.execute(
        "UPDATE users SET password_hash = ?, failed_login_count = 0, locked_until = NULL WHERE id = ?",
        (hash_password(password), user_id),
    )
    log_access(conn, "password_reset", user_id=actor_id, target_type="account", target_id=user_id)
    conn.commit()
    return {"user": _public(_get_row(conn, user_id)), "initial_password": password}


def unlock(conn: sqlite3.Connection, actor_id: int, user_id: int) -> Dict[str, Any]:
    _get_row(conn, user_id)
    conn.execute("UPDATE users SET failed_login_count = 0, locked_until = NULL WHERE id = ?", (user_id,))
    log_access(conn, "unlock", user_id=actor_id, target_type="account", target_id=user_id)
    conn.commit()
    return _public(_get_row(conn, user_id))


def list_teams(conn: sqlite3.Connection) -> list:
    """啟用中的組別（含所屬部門），給職缺與主管的組別選單用。"""
    rows = conn.execute(
        "SELECT t.id, t.name, t.department_id, d.name AS department FROM teams t "
        "JOIN departments d ON d.id = t.department_id WHERE t.is_active = 1 AND d.is_active = 1 "
        "ORDER BY d.id, t.name"
    ).fetchall()
    return [
        {"id": r["id"], "name": r["name"], "department_id": r["department_id"], "department": r["department"]}
        for r in rows
    ]


def list_recruiters(conn: sqlite3.Connection) -> list:
    """啟用中的招募專員，給職缺的負責招募選單用。"""
    rows = conn.execute(
        "SELECT id, name FROM users WHERE role = 'recruiter' AND is_active = 1 ORDER BY name"
    ).fetchall()
    return [{"id": r["id"], "name": r["name"]} for r in rows]

