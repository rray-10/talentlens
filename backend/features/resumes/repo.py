# 履歷查詢（SQL 集中在這裡；資料表欄位改名時只需要改這個檔案）
from __future__ import annotations

import math
import sqlite3
from dataclasses import dataclass

from backend.core.permissions import resume_visible

from .current_user import CurrentUser, scope_condition

PAGE_SIZE = 20

STATUSES = ("待篩選", "已轉寄主管", "面試中", "已錄取", "未錄取")
SOURCES = ("A 人力銀行", "B 人力銀行", "C 打工平台", "D 人才網", "內推", "自行投遞")

# 排序欄位（網址 sort 參數）→ SQL 運算式
# 狀態依流程順序排，不依字面
SORT_COLUMNS: dict[str, str] = {
    "received_at": "v.received_at",
    "name": "v.name",
    "job": "v.job_title",
    "source": "v.source",
    "education": "v.school",
    "experience": "v.experience_min_years",
    "status": "CASE v.status "
    + " ".join(f"WHEN '{s}' THEN {i}" for i, s in enumerate(STATUSES))
    + " END",
    "recruiter": "v.recruiter",
}
DEFAULT_SORT = "received_at"
DEFAULT_ORDER = "desc"

UNCLASSIFIED = "unclassified"


@dataclass(frozen=True)
class ResumeListFilters:
    q: str | None = None
    job: int | str | None = None  # 職缺 id，或 UNCLASSIFIED
    source: str | None = None
    status: str | None = None
    received_from: str | None = None  # YYYY-MM-DD
    received_to: str | None = None  # YYYY-MM-DD，含當天
    exp_min: int | None = None
    exp_max: int | None = None
    parse_failed: bool = False


@dataclass(frozen=True)
class ResumeListPage:
    items: list[dict[str, object]]
    total: int
    page: int
    page_size: int


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _to_iso(taipei_time: str | None) -> str | None:
    """資料庫存台北時間 'YYYY-MM-DD HH:MM:SS'，API 一律回帶時區的 ISO 8601。"""
    if taipei_time is None:
        return None
    return taipei_time.replace(" ", "T") + "+08:00"


def _where(user: CurrentUser, f: ResumeListFilters) -> tuple[str, list[object]]:
    scope_sql, params = scope_condition(user, "v")
    conditions = [scope_sql]

    if f.q:
        like = f"%{_escape_like(f.q)}%"
        conditions.append(
            "(v.name LIKE ? ESCAPE '\\' OR v.email LIKE ? ESCAPE '\\'"
            " OR v.skills LIKE ? ESCAPE '\\' OR v.school LIKE ? ESCAPE '\\')"
        )
        params += [like, like, like, like]
    if f.job == UNCLASSIFIED:
        conditions.append("v.job_id IS NULL")
    elif f.job is not None:
        conditions.append("v.job_id = ?")
        params.append(f.job)
    if f.source:
        conditions.append("v.source = ?")
        params.append(f.source)
    if f.status:
        conditions.append("v.status = ?")
        params.append(f.status)
    if f.received_from:
        conditions.append("v.received_at >= ?")
        params.append(f"{f.received_from} 00:00:00")
    if f.received_to:
        conditions.append("v.received_at < date(?, '+1 day')")
        params.append(f.received_to)
    if f.exp_min is not None or f.exp_max is not None:
        # 有年資條件時，年資未解析的不出現
        conditions.append("v.experience_min_years IS NOT NULL")
        if f.exp_min is not None:
            conditions.append("v.experience_min_years >= ?")
            params.append(f.exp_min)
        if f.exp_max is not None:
            conditions.append("v.experience_min_years <= ?")
            params.append(f.exp_max)
    if f.parse_failed:
        conditions.append("v.parse_failed = 1")

    return " AND ".join(conditions), params


def _order_by(sort: str, order: str) -> str:
    column = SORT_COLUMNS[sort]
    direction = "ASC" if order == "asc" else "DESC"
    # 空值一律排最後；同值時依 id 讓順序固定（上一份／下一份需要穩定順序）
    return f"({column}) IS NULL, {column} {direction}, v.id {direction}"


def resume_access(conn: sqlite3.Connection, user: CurrentUser, resume_id: int) -> str:
    """這位使用者能不能看這份履歷（含已封存）：'ok'、'not_found'（不存在）或 'forbidden'（不在資料範圍）。"""
    if conn.execute("SELECT 1 FROM resumes WHERE id = ?", (resume_id,)).fetchone() is None:
        return "not_found"
    # 待指派（尚未對應職缺）的履歷：系統管理員與招募專員可看，規則見 core/permissions.py
    return "ok" if resume_visible(conn, user, resume_id) else "forbidden"


def list_job_options(conn: sqlite3.Connection, user: CurrentUser) -> list[dict[str, object]]:
    """篩選列「應徵職缺」的選項：目前使用者看得到的職缺。id 為 None 代表「待指派」（尚未對應職缺）。

    - admin：全部職缺，最後加「待指派」
    - recruiter：自己負責的職缺
    - manager：轉寄給自己的履歷涉及的職缺
    """
    if user.role == "admin":
        rows = conn.execute("SELECT id, title FROM jobs ORDER BY title").fetchall()
        return [{"id": r["id"], "title": r["title"]} for r in rows] + [{"id": None, "title": "待指派"}]
    if user.role == "recruiter":
        rows = conn.execute(
            "SELECT id, title FROM jobs WHERE recruiter_id = ? ORDER BY title", (user.id,)
        ).fetchall()
        return [{"id": r["id"], "title": r["title"]} for r in rows]
    scope_sql, params = scope_condition(user, "v")
    rows = conn.execute(
        f"""
        SELECT DISTINCT v.job_id AS id, v.job_title AS title
        FROM v_resume_base v
        WHERE {scope_sql} AND v.job_id IS NOT NULL
        ORDER BY v.job_title
        """,
        params,
    ).fetchall()
    return [{"id": r["id"], "title": r["title"]} for r in rows]


def list_resumes(
    conn: sqlite3.Connection,
    user: CurrentUser,
    filters: ResumeListFilters,
    sort: str = DEFAULT_SORT,
    order: str = DEFAULT_ORDER,
    page: int = 1,
    page_size: int = PAGE_SIZE,
    archived: bool = False,
) -> ResumeListPage:
    """P03 列表（未封存）；archived=True 為 P05 已封存列表，多回傳封存時間與原因。"""
    where_sql, params = _where(user, filters)
    # 表名只來自這裡的常數，不接受外部輸入
    view = "v_archived_list" if archived else "v_resume_list"

    total = conn.execute(
        f"SELECT count(*) FROM {view} v WHERE {where_sql}", params
    ).fetchone()[0]

    # 頁碼超出範圍時改到最後一頁
    last_page = max(1, math.ceil(total / page_size))
    page = min(max(page, 1), last_page)

    rows = conn.execute(
        f"""
        SELECT v.id, v.received_at, v.name, v.job_id, v.job_title, v.source,
               v.school, v.major, v.degree, v.experience_range, v.status, v.recruiter,
               v.parse_failed, v.needs_manual_fill, v.duplicate_of, v.is_read,
               v.archived_at, v.archive_reason
        FROM {view} v
        WHERE {where_sql}
        ORDER BY {_order_by(sort, order)}
        LIMIT ? OFFSET ?
        """,
        [*params, page_size, (page - 1) * page_size],
    ).fetchall()

    items = [
        {
            **({"archived_at": _to_iso(r["archived_at"]), "archive_reason": r["archive_reason"]} if archived else {}),
            "id": r["id"],
            "received_at": _to_iso(r["received_at"]),
            "name": r["name"],
            "job_id": r["job_id"],
            "job_title": r["job_title"],
            "source": r["source"],
            "school": r["school"],
            "major": r["major"],
            "degree": r["degree"],
            "experience_range": r["experience_range"],
            "status": r["status"],
            "recruiter": r["recruiter"],
            "parse_failed": bool(r["parse_failed"]),
            "needs_manual_fill": bool(r["needs_manual_fill"]),
            "duplicate_of": r["duplicate_of"],
            "is_read": bool(r["is_read"]),
        }
        for r in rows
    ]
    return ResumeListPage(items=items, total=total, page=page, page_size=page_size)


def neighbor_ids(
    conn: sqlite3.Connection,
    user: CurrentUser,
    resume_id: int,
    filters: ResumeListFilters,
    sort: str = DEFAULT_SORT,
    order: str = DEFAULT_ORDER,
) -> tuple[int | None, int | None]:
    """依列表的篩選與排序，回傳這份履歷的上一份、下一份 id（可跨頁；到頭或到尾為 None）。

    目前這份即使已不符合篩選條件（例如剛變更狀態），也放回同一個排序中定位，前後一筆照樣可用。
    已封存的履歷不在 P03 列表中，回傳 (None, None)。
    """
    where_sql, params = _where(user, filters)
    scope_sql, scope_params = scope_condition(user, "v")
    rows = conn.execute(
        f"""
        SELECT v.id FROM v_resume_list v
        WHERE ({where_sql}) OR (v.id = ? AND {scope_sql})
        ORDER BY {_order_by(sort, order)}
        """,
        [*params, resume_id, *scope_params],
    ).fetchall()
    ids = [r["id"] for r in rows]
    if resume_id not in ids:
        return None, None
    index = ids.index(resume_id)
    prev_id = ids[index - 1] if index > 0 else None
    next_id = ids[index + 1] if index + 1 < len(ids) else None
    return prev_id, next_id
