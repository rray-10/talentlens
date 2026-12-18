# 履歷查詢（SQL 集中在這裡；資料表欄位改名時只需要改這個檔案）
#
# 列表（P03）的規則：
#   - 「投遞日期」＝投遞時間（applied_at），沒有投遞時間者用收信時間；篩選與排序都用它。
#   - 篩選可多選（應徵職缺、來源管道、配對結果、流程狀態）；同一篩選內的多個值是「或」，不同篩選之間是「且」。
#   - 「配對結果」：待確認、符合、不符合，以及「可轉介」。
#   - 「流程狀態」與 P04 流程一致：待聯繫、已聯繫、已安排面試（只看未結案者），以及「結案」（所有結案原因）。
#   - 「可轉介」＝不符合、未結案，且有其他開放職缺的必要條件全部符合（見 matching.referrable_ids）。
#   - 結案以 closed_at 判斷，不看 stage：手動結案時 stage 會保留結案前的階段。
#   - 預設只列未結案、近三個月的投遞；指定投遞日期範圍時以範圍為準。
from __future__ import annotations

import calendar
import math
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from backend.core.permissions import resume_visible

from .current_user import CurrentUser, scope_condition

PAGE_SIZE = 20

MATCH_RESULTS = ("待確認", "符合", "不符合")
# 配對結果篩選的選項：三個配對結果，加上可轉介（不符合且可轉介，見 referrable_ids）
MATCH_FILTERS = MATCH_RESULTS + ("可轉介", "職缺已關閉")
STAGES = ("待聯繫", "已聯繫", "已安排面試", "錄取", "未錄取")
# 流程狀態篩選的選項：三個開放階段，加上結案（包含錄取、未錄取與各種手動結案原因）
OPEN_FLOW_STATUSES = ("待聯繫", "已聯繫", "已安排面試")
CLOSED_FLOW_STATUS = "結案"
FLOW_STATUSES = OPEN_FLOW_STATUSES + (CLOSED_FLOW_STATUS,)
SOURCES = ("104", "111", "小雞上工", "內推", "自行投遞", "其他（待確認）")
CLOSED_MODES = ("open", "all", "only")  # open：只列未結案（預設）；all：包含已結案；only：只列已結案

# 投遞日期：有投遞時間者用投遞時間，否則用收信時間
APPLIED = "COALESCE(v.applied_at, v.received_at)"

# 排序欄位（網址 sort 參數）→ SQL 運算式
# 流程狀態依流程順序排：待確認、不符合、待聯繫、已聯繫、已安排面試、錄取、未錄取，不依字面
SORT_COLUMNS: dict[str, str] = {
    "applied": APPLIED,
    "name": "v.name",
    "job": "v.job_title",
    "source": "v.source",
    "match": "CASE v.match_result WHEN '待確認' THEN 0 WHEN '不符合' THEN 1 ELSE 2 END",
    # 未進入流程：待確認在前、不符合次之；進入流程依階段順序；結案一律排最後
    "status": "CASE WHEN v.closed_at IS NOT NULL THEN 9 "
    "WHEN v.stage IS NULL THEN (CASE WHEN v.match_result = '待確認' THEN 0 ELSE 1 END) "
    "WHEN v.stage = '待聯繫' THEN 2 WHEN v.stage = '已聯繫' THEN 3 ELSE 4 END",
    # 待處理天數：等得越久越前面（投遞越早越前面）；sort=waiting 時方向與投遞日期相反
    "waiting": APPLIED,
    "recruiter": "v.recruiter",
}
DEFAULT_SORT = "applied"
DEFAULT_ORDER = "desc"

UNCLASSIFIED = "unclassified"


TAIPEI = timezone(timedelta(hours=8))


def default_since() -> str:
    """列表與首頁「可轉介」卡片共用的預設下界：只顯示近三個月的投遞（台北時間，同一日的三個月前）。"""
    today = datetime.now(TAIPEI).date()
    month = today.month - 3
    year = today.year + (month - 1) // 12
    month = (month - 1) % 12 + 1
    day = min(today.day, calendar.monthrange(year, month)[1])
    return date(year, month, day).isoformat()


@dataclass(frozen=True)
class ResumeListFilters:
    q: str | None = None
    jobs: tuple[str, ...] = ()  # 職缺 id（字串），或 UNCLASSIFIED
    sources: tuple[str, ...] = ()
    match_results: tuple[str, ...] = ()
    statuses: tuple[str, ...] = ()  # 流程狀態（見 FLOW_STATUSES）
    closed: str = "open"  # open／all／only，見 CLOSED_MODES
    received_from: str | None = None  # 投遞日期起，YYYY-MM-DD
    received_to: str | None = None  # 投遞日期迄，YYYY-MM-DD，含當天
    since: str | None = None  # 預設下界（近三個月）；只在沒有指定投遞日期時使用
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


def _in(column: str, values: tuple) -> tuple[str, list]:
    marks = ",".join("?" for _ in values)
    return f"{column} IN ({marks})", list(values)


def referrable_resume_ids(conn: sqlite3.Connection, user: CurrentUser) -> list[int]:
    """目前使用者看得到、可轉介的履歷（不符合、未結案、有其他開放職缺的必要條件全部符合）。"""
    from backend.features.resumes.matching import referrable_ids

    scope_sql, scope_params = scope_condition(user, "v")
    rows = conn.execute(
        f"SELECT v.id FROM v_resume_base v WHERE {scope_sql} AND v.closed_at IS NULL"
        " AND v.job_id IS NOT NULL",
        scope_params,
    ).fetchall()
    return sorted(referrable_ids(conn, [r["id"] for r in rows]))


def _where(conn: sqlite3.Connection, user: CurrentUser, f: ResumeListFilters) -> tuple[str, list[object]]:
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
    if f.jobs:
        ids = tuple(int(j) for j in f.jobs if j != UNCLASSIFIED)
        parts, values = [], []
        if UNCLASSIFIED in f.jobs:
            parts.append("v.job_id IS NULL")
        if ids:
            clause, vals = _in("v.job_id", ids)
            parts.append(clause)
            values += vals
        conditions.append("(" + " OR ".join(parts) + ")")
        params += values
    if f.sources:
        clause, vals = _in("v.source", f.sources)
        conditions.append(clause)
        params += vals
    if f.match_results:
        parts: list[str] = []
        values: list[object] = []
        plain = tuple(m for m in f.match_results if m in MATCH_RESULTS)
        if plain:
            clause, vals = _in("v.match_result", plain)
            parts.append(clause)
            values += vals
        if "職缺已關閉" in f.match_results:
            # A15：比對為符合、所屬職缺已關閉（即時判斷，不改履歷資料）
            parts.append("(v.match_result = '符合' AND v.job_id IN (SELECT id FROM jobs WHERE is_open = 0))")
        if "可轉介" in f.match_results:
            ids = referrable_resume_ids(conn, user)
            if ids:
                clause, vals = _in("v.id", tuple(ids))
                parts.append(clause)
                values += vals
        conditions.append("(" + " OR ".join(parts) + ")" if parts else "0 = 1")
        params += values
    if f.statuses:
        parts = []
        values = []
        open_stages = tuple(s for s in f.statuses if s in OPEN_FLOW_STATUSES)
        if open_stages:
            # 開放階段只看未結案者：手動結案時 stage 會保留，不能只看 stage
            clause, vals = _in("v.stage", open_stages)
            parts.append(f"(v.closed_at IS NULL AND {clause})")
            values += vals
        if CLOSED_FLOW_STATUS in f.statuses:
            parts.append("v.closed_at IS NOT NULL")
        conditions.append("(" + " OR ".join(parts) + ")")
        params += values
    if f.received_from:
        conditions.append(f"{APPLIED} >= ?")
        params.append(f"{f.received_from} 00:00:00")
    elif f.since:
        conditions.append(f"{APPLIED} >= ?")
        params.append(f"{f.since} 00:00:00")
    if f.received_to:
        conditions.append(f"{APPLIED} < date(?, '+1 day')")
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
    if sort == "waiting":
        # 待處理天數：desc ＝ 等最久（投遞最早）在前，與投遞日期的方向相反
        direction = "ASC" if order == "desc" else "DESC"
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
    - manager：自己是用人主管的職缺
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
    where_sql, params = _where(conn, user, filters)

    total = conn.execute(f"SELECT count(*) FROM v_resume_base v WHERE {where_sql}", params).fetchone()[0]

    # 頁碼超出範圍時改到最後一頁
    last_page = max(1, math.ceil(total / page_size))
    page = min(max(page, 1), last_page)

    if sort == MATCH_SORT:
        # 配對結果的排序需要「可轉介」（Python 計算），所以先取全部再排序分頁
        everything = match_sorted(_to_items(conn, _select_rows(conn, where_sql, params, sort, order, limit=-1)), order)
        start = (page - 1) * page_size
        return ResumeListPage(items=everything[start:start + page_size], total=total, page=page, page_size=page_size)

    rows = _select_rows(
        conn, where_sql, params, sort, order, limit=page_size, offset=(page - 1) * page_size
    )
    items = _to_items(conn, rows)
    return ResumeListPage(items=items, total=total, page=page, page_size=page_size)


MATCH_SORT = "match"
# 配對結果的第一層順序（固定）：待確認 → 不符合 → 符合
MATCH_RANK = {"待確認": 0, "不符合": 1, "符合": 2}


def match_sorted(items: list[dict[str, object]], order: str) -> list[dict[str, object]]:
    """配對結果排序：
    第一層：待確認 → 不符合 → 符合（固定）。
    第二層（同一組內）：標籤數量。標籤為 配對結果 + 職缺已關閉（只在符合）+ 可轉介。
      order 為 desc 時數量多的在前，asc 時數量少的在前。
    同數量時：可轉介排在職缺已關閉前面（只有職缺已關閉、沒有可轉介者排在後）。
    最後以編號固定順序。"""
    def key(item: dict[str, object]) -> tuple[int, int, int, int]:
        referrable = 1 if item["referrable"] else 0
        closed = 1 if item["job_closed"] and item["match_result"] == "符合" else 0
        tags = 1 + closed + referrable
        count = -tags if order != "asc" else tags
        return (MATCH_RANK.get(str(item["match_result"]), 3), count, -referrable, -int(item["id"]))

    return sorted(items, key=key)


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
        SELECT v.id, v.received_at, {APPLIED} AS applied_at, v.name, v.job_id, v.job_title, v.source,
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


def _missing_for_failed(conn: sqlite3.Connection, rows: list[sqlite3.Row]) -> dict[int, list[str]]:
    """履歷資料不完整的列：缺哪些必要欄位（與詳情頁相同的規則，見 detail.missing_fields）。其他列不計算。"""
    from backend.features.resumes.detail import missing_fields

    failed = [r["id"] for r in rows if r["parse_failed"]]
    if not failed:
        return {}
    marks = ",".join("?" for _ in failed)
    resumes = {
        r["id"]: dict(r)
        for r in conn.execute(
            f"SELECT id, name, email, phone, degree, job_id FROM resumes WHERE id IN ({marks})", failed
        )
    }
    return {rid: missing_fields(resumes[rid]) for rid in failed}


def closed_job_ids(conn: sqlite3.Connection) -> set[int]:
    """目前已關閉的職缺 id（A15）。"""
    return {row["id"] for row in conn.execute("SELECT id FROM jobs WHERE is_open = 0")}


def _to_items(conn: sqlite3.Connection, rows: list[sqlite3.Row]) -> list[dict[str, object]]:
    from backend.features.resumes.matching import referrable_ids

    closed_jobs = closed_job_ids(conn)

    summaries = condition_summaries(conn, [r["id"] for r in rows])
    missing = _missing_for_failed(conn, rows)
    # 配對結果「可轉介」：所有未結案的履歷都需要判定（A12）
    referrable = set(referrable_ids(conn, [r["id"] for r in rows if r["closed_at"] is None]))
    return [
        {
            "id": r["id"],
            "condition_summary": summaries.get(r["id"], ""),
            "referrable": r["id"] in referrable,
            "job_closed": r["job_id"] in closed_jobs,
            "applied_at": _to_iso(r["applied_at"]),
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
            # 解析失敗時缺的必要欄位（供解析失敗標籤的提示）
            "missing_fields": missing.get(r["id"], []),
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
    where_sql, params = _where(conn, user, filters)
    total = conn.execute(
        f"SELECT count(*) FROM v_resume_base v WHERE {where_sql}", params
    ).fetchone()[0]
    if total > limit:
        raise ExportTooLargeError(total, limit)
    items = _to_items(conn, _select_rows(conn, where_sql, params, sort, order, limit=limit))
    return match_sorted(items, order) if sort == MATCH_SORT else items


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
    where_sql, params = _where(conn, user, filters)
    scope_sql, scope_params = scope_condition(user, "v")
    combined_sql = f"({where_sql}) OR (v.id = ? AND {scope_sql})"
    combined_params = [*params, resume_id, *scope_params]
    if sort == MATCH_SORT:
        # 配對結果的順序需要「可轉介」與「職缺已關閉」，與列表同樣在 Python 排序
        items = match_sorted(_to_items(conn, _select_rows(conn, combined_sql, combined_params, sort, order, limit=-1)), order)
        ids = [item["id"] for item in items]
    else:
        rows = conn.execute(
            f"""
            SELECT v.id FROM v_resume_base v
            WHERE {combined_sql}
            ORDER BY {_order_by(sort, order)}
            """,
            combined_params,
        ).fetchall()
        ids = [r["id"] for r in rows]
    if resume_id not in ids:
        return None, None
    index = ids.index(resume_id)
    prev_id = ids[index - 1] if index > 0 else None
    next_id = ids[index + 1] if index + 1 < len(ids) else None
    return prev_id, next_id
