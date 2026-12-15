# 職缺與負責人（P07）服務：建立、編輯、開關職缺、平台職缺名稱對照（負責人：欣芮）
# 規則見 ARCHITECTURE.md 第 22、23 節。資料庫觸發器是最後防線，這裡先檢查並回傳清楚的錯誤。
import sqlite3
from typing import Any, Dict, List, Optional, Tuple

from backend.core import clock
from backend.core.access_log import log_access
from backend.core.errors import ApiError
from backend.features.jobs.normalize import normalize_title

SOURCES = ("104", "111", "小雞上工", "內推", "自行投遞", "其他（待確認）")
MAX_TITLE = 50
MAX_PLATFORM_TITLE = 100


def _validation(message: str) -> ApiError:
    return ApiError(400, "VALIDATION_ERROR", message)


def _clean_title(raw: Any) -> str:
    title = str(raw or "").strip()
    if title == "":
        raise _validation("職缺名稱為必填")
    if len(title) > MAX_TITLE:
        raise _validation(f"職缺名稱最多 {MAX_TITLE} 字")
    return title


def _ensure_title_free(conn: sqlite3.Connection, title: str, exclude_id: Optional[int]) -> None:
    row = conn.execute("SELECT id FROM jobs WHERE title = ? AND id IS NOT ?", (title, exclude_id)).fetchone()
    if row is not None:
        raise ApiError(409, "TITLE_EXISTS", "已有同名職缺")


def _active_department(conn: sqlite3.Connection, department_id: Any) -> int:
    if not isinstance(department_id, int) or isinstance(department_id, bool):
        raise _validation("請選擇部門")
    row = conn.execute("SELECT 1 FROM departments WHERE id = ? AND is_active = 1", (department_id,)).fetchone()
    if row is None:
        raise ApiError(400, "DEPARTMENT_INVALID", "請從部門清單中選擇")
    return department_id



def _active_user(conn: sqlite3.Connection, user_id: Any, role: str, code: str, message: str) -> int:
    if not isinstance(user_id, int) or isinstance(user_id, bool):
        raise ApiError(400, code, message)
    row = conn.execute("SELECT 1 FROM users WHERE id = ? AND role = ? AND is_active = 1", (user_id, role)).fetchone()
    if row is None:
        raise ApiError(400, code, message)
    return user_id


def _clean_aliases(conn: sqlite3.Connection, aliases: List[Dict[str, Any]], job_id: Optional[int]) -> List[Tuple[str, str, str]]:
    """回傳 (source, platform_title, normalized_title)；同一職缺內重複的會合併，與其他職缺衝突則拒絕。"""
    cleaned: Dict[Tuple[str, str], Tuple[str, str, str]] = {}
    for item in aliases:
        source = str(item.get("source") or "").strip()
        title = str(item.get("platform_title") or "").strip()
        if source not in SOURCES:
            raise _validation("來源管道不正確")
        if title == "" or len(title) > MAX_PLATFORM_TITLE:
            raise _validation(f"平台職缺名稱為必填，最多 {MAX_PLATFORM_TITLE} 字")
        cleaned[(source, title)] = (source, title, normalize_title(title))

    for source, title, _ in cleaned.values():
        row = conn.execute(
            "SELECT j.title FROM job_aliases a JOIN jobs j ON j.id = a.job_id "
            "WHERE a.source = ? AND a.platform_title = ? AND a.job_id IS NOT ?",
            (source, title, job_id),
        ).fetchone()
        if row is not None:
            raise ApiError(409, "ALIAS_CONFLICT", f"此名稱已對應到「{row['title']}」")
    return list(cleaned.values())


def _replace_aliases(conn: sqlite3.Connection, job_id: int, aliases: List[Tuple[str, str, str]]) -> None:
    conn.execute("DELETE FROM job_aliases WHERE job_id = ?", (job_id,))
    for source, title, normalized in aliases:
        conn.execute(
            "INSERT INTO job_aliases (job_id, source, platform_title, normalized_title) VALUES (?, ?, ?, ?)",
            (job_id, source, title, normalized),
        )


def _job_row(conn: sqlite3.Connection, job_id: int) -> sqlite3.Row:
    row = conn.execute(
        "SELECT j.id, j.title, j.department_id, d.name AS department, "
        "j.recruiter_id, ur.name AS recruiter, j.hiring_manager_id, um.name AS hiring_manager, "
        "um.department_id AS hiring_manager_department_id, j.is_open, "
        "(SELECT COUNT(*) FROM job_aliases a WHERE a.job_id = j.id) AS alias_count, "
        "j.employment_type, j.headcount, j.opened_at, j.work_location, j.salary_min, j.salary_max, j.salary_unit, "
        "(SELECT COUNT(*) FROM job_conditions c WHERE c.job_id = j.id AND c.is_active = 1 AND c.type = '必要') AS required_count, "
        "(SELECT COUNT(*) FROM job_conditions c WHERE c.job_id = j.id AND c.is_active = 1 AND c.type = '加分') AS preferred_count "
        "FROM jobs j "
        "JOIN departments d ON d.id = j.department_id "
        "JOIN users ur ON ur.id = j.recruiter_id "
        "JOIN users um ON um.id = j.hiring_manager_id "
        "WHERE j.id = ?",
        (job_id,),
    ).fetchone()
    if row is None:
        raise ApiError(404, "NOT_FOUND", "找不到此職缺")
    return row


def _public(conn: sqlite3.Connection, job_id: int, with_aliases: bool) -> Dict[str, Any]:
    row = _job_row(conn, job_id)
    data = {
        "id": row["id"],
        "title": row["title"],
        "department_id": row["department_id"],
        "department": row["department"],
        "recruiter_id": row["recruiter_id"],
        "recruiter": row["recruiter"],
        "hiring_manager_id": row["hiring_manager_id"],
        "hiring_manager": row["hiring_manager"],
        "is_open": bool(row["is_open"]),
        "alias_count": row["alias_count"],
        "employment_type": row["employment_type"],
        "headcount": row["headcount"],
        "opened_at": row["opened_at"],
        "work_location": row["work_location"],
        "salary_min": row["salary_min"],
        "salary_max": row["salary_max"],
        "salary_unit": row["salary_unit"],
        "required_count": row["required_count"],
        "preferred_count": row["preferred_count"],
    }
    if with_aliases:
        rows = conn.execute(
            "SELECT id, source, platform_title FROM job_aliases WHERE job_id = ? ORDER BY source, platform_title",
            (job_id,),
        ).fetchall()
        data["aliases"] = [{"id": r["id"], "source": r["source"], "platform_title": r["platform_title"]} for r in rows]
    return data


def list_jobs(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    ids = conn.execute("SELECT id FROM jobs ORDER BY is_open DESC, id").fetchall()
    return [_public(conn, row["id"], with_aliases=False) for row in ids]


def get_job(conn: sqlite3.Connection, job_id: int) -> Dict[str, Any]:
    return _public(conn, job_id, with_aliases=True)


def create_job(conn: sqlite3.Connection, actor_id: int, data: Dict[str, Any]) -> Dict[str, Any]:
    title = _clean_title(data.get("title"))
    _ensure_title_free(conn, title, None)
    department_id = _active_department(conn, data.get("department_id"))
    recruiter_id = _active_user(conn, data.get("recruiter_id"), "recruiter", "RECRUITER_INVALID", "請選擇啟用中的招募專員")
    hiring_manager_id = _active_user(
        conn, data.get("hiring_manager_id"), "manager", "MANAGER_INVALID", "請選擇啟用中的用人主管"
    )
    aliases = _clean_aliases(conn, data.get("aliases") or [], None)

    try:
        cursor = conn.execute(
            "INSERT INTO jobs (title, department_id, recruiter_id, hiring_manager_id) VALUES (?, ?, ?, ?)",
            (title, department_id, recruiter_id, hiring_manager_id),
        )
    except sqlite3.IntegrityError:
        conn.rollback()
        raise ApiError(409, "TITLE_EXISTS", "已有同名職缺")
    job_id = cursor.lastrowid
    _replace_aliases(conn, job_id, aliases)
    log_access(conn, "job_create", user_id=actor_id, target_type="job", target_id=job_id)
    conn.commit()
    return get_job(conn, job_id)


def update_job(conn: sqlite3.Connection, actor_id: int, job_id: int, changes: Dict[str, Any]) -> Dict[str, Any]:
    current = _job_row(conn, job_id)

    title = _clean_title(changes["title"]) if "title" in changes else current["title"]
    if title != current["title"]:
        _ensure_title_free(conn, title, job_id)

    department_id = (
        _active_department(conn, changes["department_id"]) if "department_id" in changes else current["department_id"]
    )
    recruiter_id = (
        _active_user(conn, changes["recruiter_id"], "recruiter", "RECRUITER_INVALID", "請選擇啟用中的招募專員")
        if "recruiter_id" in changes
        else current["recruiter_id"]
    )
    hiring_manager_id = (
        _active_user(conn, changes["hiring_manager_id"], "manager", "MANAGER_INVALID", "請選擇啟用中的用人主管")
        if "hiring_manager_id" in changes
        else current["hiring_manager_id"]
    )

    aliases = None
    if changes.get("aliases") is not None:
        aliases = _clean_aliases(conn, changes["aliases"], job_id)

    try:
        conn.execute(
            "UPDATE jobs SET title = ?, department_id = ?, recruiter_id = ?, hiring_manager_id = ? WHERE id = ?",
            (title, department_id, recruiter_id, hiring_manager_id, job_id),
        )
    except sqlite3.IntegrityError as error:
        conn.rollback()
        raise ApiError(400, "VALIDATION_ERROR", str(error))

    rematched = 0
    if aliases is not None:
        _replace_aliases(conn, job_id, aliases)
        rematched = rematch_pending(conn, actor_id, commit=False)
    log_access(conn, "job_update", user_id=actor_id, target_type="job", target_id=job_id)
    conn.commit()
    result = get_job(conn, job_id)
    result["rematched"] = rematched
    return result


def set_open(conn: sqlite3.Connection, actor_id: int, job_id: int, is_open: bool) -> Dict[str, Any]:
    _job_row(conn, job_id)
    # 關閉職缺不刪除履歷；已歸入的履歷仍看得到，新來信仍可歸入（ARCHITECTURE.md 第 23 節）
    conn.execute("UPDATE jobs SET is_open = ? WHERE id = ?", (1 if is_open else 0, job_id))
    log_access(conn, "job_open" if is_open else "job_close", user_id=actor_id, target_type="job", target_id=job_id)
    conn.commit()
    return get_job(conn, job_id)


def rematch_pending(conn: sqlite3.Connection, actor_id: Optional[int], commit: bool = True) -> int:
    """依最新的別名表，重新比對待指派的履歷；只有唯一對應到一個職缺時才自動歸入。回傳歸入筆數。"""
    mapping: Dict[str, set] = {}
    for row in conn.execute("SELECT normalized_title, job_id FROM job_aliases").fetchall():
        mapping.setdefault(row["normalized_title"], set()).add(row["job_id"])

    matched = 0
    pending = conn.execute(
        "SELECT id, platform_title FROM resumes "
        "WHERE job_id IS NULL AND closed_at IS NULL AND platform_title IS NOT NULL"
    ).fetchall()
    for resume in pending:
        candidates = mapping.get(normalize_title(resume["platform_title"]), set())
        if len(candidates) != 1:
            continue
        (job_id,) = candidates
        if actor_id is None:
            # 沒有操作人（例如系統自動）時無法寫入 CHECK 所需的指派者，略過
            continue
        conn.execute(
            "UPDATE resumes SET job_id = ?, job_assigned_by = ?, job_assigned_at = ?, updated_by = ? WHERE id = ?",
            (job_id, actor_id, clock.now_str(), actor_id, resume["id"]),
        )
        log_access(conn, "assign_job", user_id=actor_id, target_type="resume", target_id=resume["id"])
        matched += 1
    if commit:
        conn.commit()
    return matched


def list_job_options(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    """職缺選項（指派彈窗用）：招募專員與系統管理員可讀；不含別名與內部欄位。"""
    rows = conn.execute(
        "SELECT j.id, j.title, j.department_id, d.name AS department, "
        "j.recruiter_id, ur.name AS recruiter, j.hiring_manager_id, um.name AS hiring_manager, j.is_open "
        "FROM jobs j JOIN departments d ON d.id = j.department_id "
        "JOIN users ur ON ur.id = j.recruiter_id JOIN users um ON um.id = j.hiring_manager_id "
        "ORDER BY j.is_open DESC, j.title"
    ).fetchall()
    return [
        {
            "id": r["id"],
            "title": r["title"],
            "department_id": r["department_id"],
            "department": r["department"],
            "recruiter_id": r["recruiter_id"],
            "recruiter": r["recruiter"],
            "hiring_manager_id": r["hiring_manager_id"],
            "hiring_manager": r["hiring_manager"],
            "is_open": bool(r["is_open"]),
        }
        for r in rows
    ]


def job_conditions(conn: sqlite3.Connection, job_id: int) -> Dict[str, Any]:
    """職缺條件明細（唯讀，P07）：目前有效的條件，依必要、加分分開，附 Excel 原文與列號。"""
    _job_row(conn, job_id)  # 找不到職缺回 404
    rows = conn.execute(
        "SELECT c.type, c.kind, c.value, c.raw_text, c.source_row, b.file_name FROM job_conditions c"
        " JOIN job_condition_batches b ON b.id = c.import_batch_id"
        " WHERE c.job_id = ? AND c.is_active = 1 ORDER BY c.type = '必要' DESC, c.source_row",
        (job_id,),
    ).fetchall()
    items = [
        {"type": r["type"], "kind": r["kind"], "value": r["value"], "raw_text": r["raw_text"],
         "source_row": r["source_row"], "file_name": r["file_name"]}
        for r in rows
    ]
    return {
        "required": [i for i in items if i["type"] == "必要"],
        "preferred": [i for i in items if i["type"] == "加分"],
    }
