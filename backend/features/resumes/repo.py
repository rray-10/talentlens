# 履歷查詢（SQL 集中在這裡；資料表欄位改名時只需要改這個檔案）
#
# 改版後（migration 0010–0015）：
#   - 配對結果 match_result（待確認、符合、不符合）與流程階段 stage 是兩個欄位。
#   - 結案是獨立旗標 closed_at，不是狀態。P03 預設只列未結案；「包含已結案」與「僅已結案」用 closed 參數。
#   - 預設只顯示近三個月的投遞（由 router 傳入 since）；有指定收信日期範圍時以範圍為準。
from __future__ import annotations

import math
import sqlite3
from dataclasses import dataclass

from backend.core.permissions import resume_visible

from .current_user import CurrentUser, scope_condition

PAGE_SIZE = 20

MATCH_RESULTS = ("待確認", "符合", "不符合")
STAGES = ("待聯繫", "已聯繫", "已安排面試", "錄取", "未錄取")
SOURCES = ("104", "111", "小雞上工", "內推", "自行投遞", "其他（待確認）")
CLOSED_MODES = ("open", "all", "only")  # open：只列未結案（預設）；all：包含已結案；only：只列已結案

# 排序欄位（網址 sort 參數）→ SQL 運算式
# 「結果」依流程順序排：待確認、不符合、待聯繫、已聯繫、已安排面試、錄取、未錄取，不依字面
SORT_COLUMNS: dict[str, str] = {
    "received_at": "v.received_at",
    "name": "v.name",
    "job": "v.job_title",
    "source": "v.source",
    "education": "v.school",
    "experience": "v.experience_min_years",
    "result": "CASE COALESCE(v.stage, v.match_result) "
    "WHEN '待確認' THEN 0 WHEN '不符合' THEN 1 "
    + " ".join(f"WHEN '{s}' THEN {i + 2}" for i, s in enumerate(STAGES))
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
    match_result: str | None = None
    stage: str | None = None
    closed: str = "open"  # open／all／only，見 CLOSED_MODES
    received_from: str | None = None  # YYYY-MM-DD
    received_to: str | None = None  # YYYY-MM-DD，含當天
    since: str | None = None  # 預設下界（近三個月）；只在沒有指定收信日期時使用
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

    if f.closed == "open":
        conditions.append("v.closed_at IS NULL")
    elif f.closed == "only":
        conditions.append("v.closed_at IS NOT NULL")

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
    if f.match_result:
        conditions.append("v.match_result = ?")
        params.append(f.match_result)
    if f.stage:
        conditions.append("v.stage = ?")
        params.append(f.stage)
    if f.received_from:
        conditions.append("v.received_at >= ?")
        params.append(f"{f.received_from} 00:00:00")
    elif f.since:
        conditions.append("v.received_at >= ?")
        params.append(f"{f.since} 00:00:00")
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
    """這位使用者能不能看這份履歷（含已結案）：'ok'、'not_found'（不存在）或 'forbidden'（不在資料範圍）。"""
    if conn.execute("SELECT 1 FROM resumes WHERE id = ?", (resume_id,)).fetchone() is None:
        return "not_found"
    # 待指派（尚未對應職缺）的履歷：系統管理員與招募專員可看，規則見 core/permissions.py
    return "ok" if resume_visible(conn, user, resume_id) else "forbidden"


def list_job_options(conn: sqlite3.Connection, user: CurrentUser) -> list[dict[str, object]]:
    """篩選列「應徵職缺」的選項：目前使用者看得到的職缺。id 為 None 代表「待指派」（尚未對應職缺）。

    - admin：全部職缺，最後加「待指派」
    - recruiter：自己負責的職缺
    - manager：只有本版不開放（scope 為 0 筆）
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


def condition_summaries(conn: sqlite3.Connection, resume_ids: list[int]) -> dict[int, str]:
    """列表的「條件摘要」：不符合者列出缺的必要條件；待確認者列出待判定的條件；全部通過為「必要條件皆通過」。"""
    if not resume_ids:
        return {}
    marks = ",".join("?" for _ in resume_ids)
    rows = conn.execute(
        f"SELECT m.resume_id, c.type, c.raw_text, m.verdict FROM resume_match_results m"
        f" JOIN job_conditions c ON c.id = m.condition_id WHERE m.resume_id IN ({marks}) AND c.type = '必要'"
        " ORDER BY c.id",
        resume_ids,
    ).fetchall()
    grouped: dict[int, dict[str, list[str]]] = {}
    for r in rows:
        bucket = grouped.setdefault(r["resume_id"], {"不符合": [], "待確認": [], "符合": []})
        bucket[r["verdict"]].append(r["raw_text"])
    out: dict[int, str] = {}
    for rid, bucket in grouped.items():
        if bucket["不符合"]:
            out[rid] = "缺：" + "、".join(bucket["不符合"])
        elif bucket["待確認"]:
            out[rid] = "待判定：" + "、".join(bucket["待確認"])
        else:
            out[rid] = "必要條件皆通過"
    return out


def list_resumes(
    conn: sqlite3.Connection,
    user: CurrentUser,
    filters: ResumeListFilters,
    sort: str = DEFAULT_SORT,
    order: str = DEFAULT_ORDER,
    page: int = 1,
    page_size: int = PAGE_SIZE,
) -> ResumeListPage:
    """P03 列表；filters.closed 決定是否包含已結案。每頁 20 筆。"""
    where_sql, params = _where(user, filters)

    total = conn.execute(
        f"SELECT count(*) FROM v_resume_base v WHERE {where_sql}", params
    ).fetchone()[0]

    # 頁碼超出範圍時改到最後一頁
    last_page = max(1, math.ceil(total / page_size))
    page = min(max(page, 1), last_page)

    rows = _select_rows(
        conn, where_sql, params, sort, order, limit=page_size, offset=(page - 1) * page_size
    )
    items = _to_items(conn, rows)
    return ResumeListPage(items=items, total=total, page=page, page_size=page_size)


def _select_rows(
    conn: sqlite3.Connection,
    where_sql: str,
    params: list[object],
    sort: str,
    order: str,
    *,
    limit: int,
    offset: int = 0,
) -> list[sqlite3.Row]:
    return conn.execute(
        f"""
        SELECT v.id, v.received_at, v.name, v.job_id, v.job_title, v.source,
               v.school, v.major, v.degree, v.experience_range, v.origin,
               v.match_result, v.stage, v.closed_at, v.close_reason,
               v.recruiter, v.parse_failed, v.needs_manual_fill, v.is_read
        FROM v_resume_base v
        WHERE {where_sql}
        ORDER BY {_order_by(sort, order)}
        LIMIT ? OFFSET ?
        """,
        [*params, limit, offset],
    ).fetchall()


def _to_items(conn: sqlite3.Connection, rows: list[sqlite3.Row]) -> list[dict[str, object]]:
    summaries = condition_summaries(conn, [r["id"] for r in rows])
    return [
        {
            "id": r["id"],
            "condition_summary": summaries.get(r["id"], ""),
            "received_at": _to_iso(r["received_at"]),
            "name": r["name"],
            "job_id": r["job_id"],
            "job_title": r["job_title"],
            "source": r["source"],
            "school": r["school"],
            "major": r["major"],
            "degree": r["degree"],
            "experience_range": r["experience_range"],
            "origin": r["origin"],
            "match_result": r["match_result"],
            "stage": r["stage"],
            "closed_at": _to_iso(r["closed_at"]),
            "close_reason": r["close_reason"],
            "recruiter": r["recruiter"],
            "parse_failed": bool(r["parse_failed"]),
            "needs_manual_fill": bool(r["needs_manual_fill"]),
            "is_read": bool(r["is_read"]),
        }
        for r in rows
    ]


class ExportTooLargeError(ValueError):
    def __init__(self, total: int, limit: int) -> None:
        super().__init__(f"{total} > {limit}")
        self.total = total
        self.limit = limit


def list_resumes_for_export(
    conn: sqlite3.Connection,
    user: CurrentUser,
    filters: ResumeListFilters,
    sort: str = DEFAULT_SORT,
    order: str = DEFAULT_ORDER,
    *,
    limit: int,
) -> list[dict[str, object]]:
    """匯出 Excel：與 P03 列表相同的資料範圍、篩選與排序，但不分頁。超過 limit 筆時拋出 ExportTooLargeError。"""
    where_sql, params = _where(user, filters)
    total = conn.execute(
        f"SELECT count(*) FROM v_resume_base v WHERE {where_sql}", params
    ).fetchone()[0]
    if total > limit:
        raise ExportTooLargeError(total, limit)
    return _to_items(conn, _select_rows(conn, where_sql, params, sort, order, limit=limit))


def neighbor_ids(
    conn: sqlite3.Connection,
    user: CurrentUser,
    resume_id: int,
    filters: ResumeListFilters,
    sort: str = DEFAULT_SORT,
    order: str = DEFAULT_ORDER,
) -> tuple[int | None, int | None]:
    """依列表的篩選與排序，回傳這份履歷的上一份、下一份 id（可跨頁；到頭或到尾為 None）。

    目前這份即使已不符合篩選條件（例如剛結案），也放回同一個排序中定位，前後一筆照樣可用。
    """
    where_sql, params = _where(user, filters)
    scope_sql, scope_params = scope_condition(user, "v")
    rows = conn.execute(
        f"""
        SELECT v.id FROM v_resume_base v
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
