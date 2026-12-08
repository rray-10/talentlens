# 組別管理（負責人：欣芮）。組別屬於部門；可新增、改名、停用、啟用。
# 不提供刪除：組別可能已被職缺或主管引用。改部門只在未被引用時允許。
import sqlite3
from typing import Any, Dict, Optional

from backend.core.access_log import log_access
from backend.core.errors import ApiError

MAX_NAME = 50


def _clean_name(raw: Any) -> str:
    name = str(raw or "").strip()
    if name == "":
        raise ApiError(400, "VALIDATION_ERROR", "組別名稱為必填")
    if len(name) > MAX_NAME:
        raise ApiError(400, "VALIDATION_ERROR", f"組別名稱最多 {MAX_NAME} 字")
    return name


def _active_department(conn: sqlite3.Connection, department_id: Any) -> int:
    if not isinstance(department_id, int) or isinstance(department_id, bool):
        raise ApiError(400, "VALIDATION_ERROR", "請選擇部門")
    row = conn.execute("SELECT 1 FROM departments WHERE id = ? AND is_active = 1", (department_id,)).fetchone()
    if row is None:
        raise ApiError(400, "DEPARTMENT_INVALID", "請從部門清單中選擇")
    return department_id


def _ensure_name_free(conn: sqlite3.Connection, department_id: int, name: str, exclude_id: Optional[int]) -> None:
    row = conn.execute(
        "SELECT id FROM teams WHERE department_id = ? AND name = ? AND id IS NOT ?",
        (department_id, name, exclude_id),
    ).fetchone()
    if row is not None:
        raise ApiError(409, "TEAM_EXISTS", "此部門已有同名組別")


def _row(conn: sqlite3.Connection, team_id: int) -> sqlite3.Row:
    row = conn.execute(
        "SELECT t.id, t.name, t.department_id, d.name AS department, t.is_active, "
        "(SELECT COUNT(*) FROM jobs j WHERE j.team_id = t.id) AS job_count, "
        "(SELECT COUNT(*) FROM users u WHERE u.team_id = t.id) AS member_count "
        "FROM teams t JOIN departments d ON d.id = t.department_id WHERE t.id = ?",
        (team_id,),
    ).fetchone()
    if row is None:
        raise ApiError(404, "NOT_FOUND", "找不到此組別")
    return row


def _public(row: sqlite3.Row) -> Dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "department_id": row["department_id"],
        "department": row["department"],
        "is_active": bool(row["is_active"]),
        "job_count": row["job_count"],
        "member_count": row["member_count"],
    }


def list_teams(conn: sqlite3.Connection) -> list:
    rows = conn.execute(
        "SELECT t.id FROM teams t JOIN departments d ON d.id = t.department_id ORDER BY d.id, t.name"
    ).fetchall()
    return [_public(_row(conn, r["id"])) for r in rows]


def create_team(conn: sqlite3.Connection, actor_id: Optional[int], name: Any, department_id: Any) -> Dict[str, Any]:
    clean_name = _clean_name(name)
    dept = _active_department(conn, department_id)
    _ensure_name_free(conn, dept, clean_name, None)
    cursor = conn.execute("INSERT INTO teams (department_id, name) VALUES (?, ?)", (dept, clean_name))
    log_access(conn, "team_create", user_id=actor_id, target_type="team", target_id=cursor.lastrowid)
    conn.commit()
    return _public(_row(conn, cursor.lastrowid))


def update_team(conn: sqlite3.Connection, actor_id: int, team_id: int, changes: Dict[str, Any]) -> Dict[str, Any]:
    current = _row(conn, team_id)
    name = _clean_name(changes["name"]) if "name" in changes else current["name"]
    dept = _active_department(conn, changes["department_id"]) if "department_id" in changes else current["department_id"]
    if dept != current["department_id"] and (current["job_count"] or current["member_count"]):
        raise ApiError(409, "TEAM_IN_USE", "此組別已有職缺或主管，不能更換部門")
    _ensure_name_free(conn, dept, name, team_id)
    conn.execute("UPDATE teams SET name = ?, department_id = ? WHERE id = ?", (name, dept, team_id))
    log_access(conn, "team_update", user_id=actor_id, target_type="team", target_id=team_id)
    conn.commit()
    return _public(_row(conn, team_id))


def set_active(conn: sqlite3.Connection, actor_id: int, team_id: int, active: bool) -> Dict[str, Any]:
    _row(conn, team_id)
    # 停用後不能再指派給新職缺或主管；既有關聯保留
    conn.execute("UPDATE teams SET is_active = ? WHERE id = ?", (1 if active else 0, team_id))
    log_access(conn, "team_enable" if active else "team_disable", user_id=actor_id,
               target_type="team", target_id=team_id)
    conn.commit()
    return _public(_row(conn, team_id))
