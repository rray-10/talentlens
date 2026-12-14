"""首頁統計（US-14）與週報統計（US-15）的查詢。

規則（依已確認的決定）：
- 「收到的履歷」只計應徵（origin = 應徵，轉介新增的履歷不算），且不含結案原因為「非應徵信」者。
- 即時卡片只計「未結案」的履歷。
- 漏斗以「所選期間收到的履歷」為同一批，結案與否都照算。
- 改版後（migration 0010–0015）：封存改為結案；轉寄已移除；「已轉寄主管」「面試中」等舊狀態不存在。
  漏斗與週報的定義需由阿圭依新流程重新確認（見 docs 待確認事項）；此處只讓查詢可以執行。
- 管理員看全部（含未分類）；招募專員只看自己負責職缺。用人主管不能看統計。
- 所有時間用台北時間。資料庫結構不變，只做查詢。
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Optional, Sequence

from ..common.errors import AppError, Forbidden, InvalidInput

TAIPEI = timezone(timedelta(hours=8))
MAX_PERIOD_DAYS = 366  # 「最長一年」

# 收到的履歷：只計應徵（轉介新增的履歷不算），排除結案原因為非應徵信者（結案與否都算）
RECEIVED_BASE = "r.origin = '應徵' AND COALESCE(r.close_reason, '') <> '非應徵信'"
# 即時卡片：未結案
LIVE_BASE = "r.closed_at IS NULL"
# 統計用的結果列表，依流程順序列出：先配對結果，再流程階段
STATUSES = ("待確認", "不符合", "待聯繫", "已聯繫", "已安排面試", "錄取", "未錄取")


# 統計錯誤統一用 AppError 的子類（可帶 HTTP 狀態碼）；保留舊名稱方便測試與既有程式
StatsError = AppError


def taipei_today() -> date:
    return datetime.now(TAIPEI).date()


@dataclass(frozen=True)
class Period:
    start: date  # 含
    end: date  # 含

    def __post_init__(self) -> None:
        if self.end < self.start:
            raise InvalidInput("迄日不可早於起日")
        if (self.end - self.start).days + 1 > MAX_PERIOD_DAYS:
            raise InvalidInput("日期區間最長一年")

    @property
    def lo(self) -> str:
        """台北時間文字的下界（含）。"""
        return f"{self.start.isoformat()} 00:00:00"

    @property
    def hi(self) -> str:
        """台北時間文字的上界（不含），即迄日的隔天 00:00。"""
        return f"{(self.end + timedelta(days=1)).isoformat()} 00:00:00"

    def previous(self) -> "Period":
        """緊接在本區間之前、長度相同的區間。"""
        length = (self.end - self.start).days + 1
        prev_end = self.start - timedelta(days=1)
        return Period(prev_end - timedelta(days=length - 1), prev_end)

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1


def _shift_years(d: date, years: int) -> date:
    try:
        return d.replace(year=d.year + years)
    except ValueError:  # 2/29 → 2/28
        return d.replace(year=d.year + years, day=28)


def compare_period(period: Period, mode: str, custom_start: Optional[date]) -> Optional[Period]:
    """對比期間：off＝不比較；lastYear＝去年同期；custom＝自訂起日，長度與本期相同。"""
    if mode == "off":
        return None
    if mode == "lastYear":
        return Period(_shift_years(period.start, -1), _shift_years(period.end, -1))
    if mode == "custom":
        if custom_start is None:
            raise InvalidInput("自訂對比期間需要起日")
        return Period(custom_start, custom_start + timedelta(days=period.days - 1))
    raise InvalidInput("對比期間的設定不正確")


def _scope(conn: sqlite3.Connection, user_id: int) -> tuple[str, tuple]:
    """回傳權限條件（後端強制套用，前端隱藏只是體驗）。"""
    row = conn.execute(
        "SELECT role, is_active FROM users WHERE id = ?", (user_id,)
    ).fetchone()
    if row is None or not row["is_active"]:
        raise Forbidden("操作者不存在或已停用")
    if row["role"] == "admin":
        return "", ()
    if row["role"] == "recruiter":
        return (
            " AND r.job_id IN (SELECT id FROM jobs WHERE recruiter_id = ?)",
            (user_id,),
        )
    raise Forbidden("用人主管不能查看統計")


def _job_filter(job_ids: Optional[Sequence[int]]) -> tuple[str, tuple]:
    """職缺篩選。None 或空清單 = 全部職缺。"""
    if not job_ids:
        return "", ()
    marks = ",".join("?" for _ in job_ids)
    return f" AND r.job_id IN ({marks})", tuple(job_ids)


def _rate(numerator: int, denominator: int) -> Optional[float]:
    """分母為 0 時回傳 None，畫面顯示「—」。"""
    if denominator == 0:
        return None
    return numerator / denominator


# ---------------------------------------------------------------------------
# 首頁四張即時卡片（不受週報日期與職缺篩選影響，只受權限影響）
# ---------------------------------------------------------------------------
def cards(conn: sqlite3.Connection, user_id: int, today: date) -> dict:
    """四張卡片。只計未結案（與履歷列表預設一致，點進去的件數才會相同）。

    - today_new：今天收到的履歷
    - matched_contact：配對結果為符合、流程階段為待聯繫（HR 準備聯繫的工作入口）
    - pending_referral：有轉介、轉介尚未成立（未回覆或求職者同意但尚未轉成新履歷）
    - parse_failed：解析失敗
    """
    scope, sp = _scope(conn, user_id)
    base = f"{LIVE_BASE}{scope}"

    def count(extra: str, params: tuple) -> int:
        return conn.execute(
            f"SELECT COUNT(*) FROM resumes r WHERE {base} AND {extra}",
            sp + params,
        ).fetchone()[0]

    today_lo = f"{today.isoformat()} 00:00:00"
    today_hi = f"{(today + timedelta(days=1)).isoformat()} 00:00:00"
    return {
        "today_new": count("r.received_at >= ? AND r.received_at < ?", (today_lo, today_hi)),
        "matched_contact": count("r.match_result = '符合' AND r.stage = '待聯繫'", ()),
        "pending_referral": count(
            "EXISTS (SELECT 1 FROM referrals f WHERE f.source_resume_id = r.id"
            " AND f.converted_resume_id IS NULL AND f.status IN ('未回覆','求職者同意'))",
            (),
        ),
        "parse_failed": count("r.parse_failed = 1", ()),
    }


# ---------------------------------------------------------------------------
# 近四週每週收件數（週一至週日；本週標示 current）
# ---------------------------------------------------------------------------
def weekly_trend(
    conn: sqlite3.Connection,
    user_id: int,
    today: date,
    job_ids: Optional[Sequence[int]] = None,
) -> list[dict]:
    scope, sp = _scope(conn, user_id)
    jobs_sql, jp = _job_filter(job_ids)
    monday = today - timedelta(days=today.weekday())
    weeks = []
    for back in (3, 2, 1, 0):
        start = monday - timedelta(weeks=back)
        period = Period(start, start + timedelta(days=6))
        count = conn.execute(
            f"""SELECT COUNT(*) FROM resumes r
                WHERE {RECEIVED_BASE}{scope}{jobs_sql}
                  AND r.received_at >= ? AND r.received_at < ?""",
            sp + jp + (period.lo, period.hi),
        ).fetchone()[0]
        weeks.append(
            {
                "start": period.start.isoformat(),
                "end": period.end.isoformat(),
                "count": count,
                "current": back == 0,
            }
        )
    return weeks


# ---------------------------------------------------------------------------
# 週報：摘要、前期比較、封存原因、各狀態、各職缺
# ---------------------------------------------------------------------------
def _summary(
    conn: sqlite3.Connection,
    user_id: int,
    period: Period,
    job_ids: Optional[Sequence[int]],
) -> dict:
    scope, sp = _scope(conn, user_id)
    jobs_sql, jp = _job_filter(job_ids)
    where = f"{RECEIVED_BASE}{scope}{jobs_sql}"
    received = conn.execute(
        f"SELECT COUNT(*) FROM resumes r WHERE {where} AND r.received_at >= ? AND r.received_at < ?",
        sp + jp + (period.lo, period.hi),
    ).fetchone()[0]
    parse_failed = conn.execute(
        f"""SELECT COUNT(*) FROM resumes r WHERE {where} AND r.parse_failed = 1
            AND r.received_at >= ? AND r.received_at < ?""",
        sp + jp + (period.lo, period.hi),
    ).fetchone()[0]
    # 符合履歷數（目前配對結果為符合；轉寄已移除，原「成功轉寄」指標改為此）
    matched = conn.execute(
        f"""SELECT COUNT(*) FROM resumes r WHERE {where} AND r.match_result = '符合'
            AND r.received_at >= ? AND r.received_at < ?""",
        sp + jp + (period.lo, period.hi),
    ).fetchone()[0]
    closed = conn.execute(
        f"""SELECT COUNT(*) FROM resumes r WHERE {where} AND r.closed_at IS NOT NULL
            AND r.closed_at >= ? AND r.closed_at < ?""",
        sp + jp + (period.lo, period.hi),
    ).fetchone()[0]
    return {
        "received": received,
        "parse_failed": parse_failed,
        "matched": matched,
        "closed": closed,
    }


def _close_reasons(
    conn: sqlite3.Connection,
    user_id: int,
    period: Period,
    job_ids: Optional[Sequence[int]],
) -> list[dict]:
    scope, sp = _scope(conn, user_id)
    jobs_sql, jp = _job_filter(job_ids)
    rows = conn.execute(
        f"""SELECT r.close_reason AS label, COUNT(*) AS n FROM resumes r
            WHERE {RECEIVED_BASE}{scope}{jobs_sql}
              AND r.closed_at IS NOT NULL AND r.closed_at >= ? AND r.closed_at < ?
            GROUP BY r.close_reason ORDER BY n DESC""",
        sp + jp + (period.lo, period.hi),
    ).fetchall()
    return [{"label": r["label"], "count": r["n"]} for r in rows]


def _status_counts(
    conn: sqlite3.Connection,
    user_id: int,
    period: Period,
    job_ids: Optional[Sequence[int]],
) -> list[dict]:
    """各結果人數：期間內收到的履歷，依「目前」的配對結果或流程階段分組。"""
    scope, sp = _scope(conn, user_id)
    jobs_sql, jp = _job_filter(job_ids)
    rows = conn.execute(
        f"""SELECT COALESCE(r.stage, r.match_result) AS label, COUNT(*) AS n FROM resumes r
            WHERE {RECEIVED_BASE}{scope}{jobs_sql}
              AND r.received_at >= ? AND r.received_at < ?
            GROUP BY COALESCE(r.stage, r.match_result)""",
        sp + jp + (period.lo, period.hi),
    ).fetchall()
    counts = {r["label"]: r["n"] for r in rows}
    # 所有結果一律列出，沒有資料的補 0
    return [{"label": s, "count": counts.get(s, 0)} for s in STATUSES]


def funnel(
    conn: sqlite3.Connection,
    user_id: int,
    period: Period,
    job_ids: Optional[Sequence[int]] = None,
) -> dict:
    """漏斗：所選期間收到的履歷為同一批，計算每批曾到達的最高階段。

    回傳總計與每個職缺的列。轉換率由「合併後的人數」相除得出，不平均百分比。
    """
    scope, sp = _scope(conn, user_id)
    jobs_sql, jp = _job_filter(job_ids)
    cohort_where = f"{RECEIVED_BASE}{scope}{jobs_sql} AND r.received_at >= ? AND r.received_at < ?"
    cohort_params = sp + jp + (period.lo, period.hi)
    rows = conn.execute(
        f"""SELECT r.job_id AS job_id, COUNT(*) AS received,
              SUM(r.match_result = '符合') AS matched,
              SUM(EXISTS (SELECT 1 FROM status_history h
                          WHERE h.resume_id = r.id AND h.event = '流程變更' AND h.new_value = '已安排面試'
                            AND h.changed_at < ?)) AS interview,
              SUM(EXISTS (SELECT 1 FROM status_history h
                          WHERE h.resume_id = r.id AND h.event = '流程變更' AND h.new_value = '錄取'
                            AND h.changed_at < ?)) AS hired
            FROM resumes r
            WHERE {cohort_where}
            GROUP BY r.job_id""",
        (period.hi, period.hi) + cohort_params,
    ).fetchall()

    titles = {
        r["id"]: r["title"]
        for r in conn.execute("SELECT id, title FROM jobs").fetchall()
    }
    by_job = []
    totals = {"received": 0, "matched": 0, "interview": 0, "hired": 0}
    for r in rows:
        counts = {
            "received": r["received"],
            "matched": r["matched"] or 0,
            "interview": r["interview"] or 0,
            "hired": r["hired"] or 0,
        }
        for key in totals:
            totals[key] += counts[key]
        by_job.append(
            {
                "job_id": r["job_id"],
                "title": titles.get(r["job_id"], "未分類") if r["job_id"] is not None else "未分類",
                **counts,
                "rates": _stage_rates(counts),
            }
        )
    by_job.sort(key=lambda row: -row["received"])
    return {"total": {**totals, "rates": _stage_rates(totals)}, "by_job": by_job}


def _stage_rates(c: dict) -> dict:
    return {
        "matched": _rate(c["matched"], c["received"]),
        "interview": _rate(c["interview"], c["matched"]),
        "hired": _rate(c["hired"], c["interview"]),
    }


def visible_jobs(conn: sqlite3.Connection, user_id: int) -> list[dict]:
    """目前使用者可以選的職缺：管理員看全部，招募專員只看自己負責的。"""
    scope, sp = _scope(conn, user_id)
    if scope:
        sql = "SELECT id, title FROM jobs WHERE recruiter_id = ? ORDER BY title"
        rows = conn.execute(sql, (user_id,)).fetchall()
    else:
        rows = conn.execute("SELECT id, title FROM jobs ORDER BY title").fetchall()
    return [{"id": r["id"], "title": r["title"]} for r in rows]


def by_source(
    conn: sqlite3.Connection,
    user_id: int,
    period: Period,
    job_ids: Optional[Sequence[int]] = None,
) -> dict:
    """履歷來源報表：每個來源的收到／符合／面試中／錄取人數與轉換率，另有總計。"""
    scope, sp = _scope(conn, user_id)
    jobs_sql, jp = _job_filter(job_ids)
    cohort_where = f"{RECEIVED_BASE}{scope}{jobs_sql} AND r.received_at >= ? AND r.received_at < ?"
    cohort_params = sp + jp + (period.lo, period.hi)
    rows = conn.execute(
        f"""SELECT COALESCE(r.source, '未填寫') AS source, COUNT(*) AS received,
              SUM(r.match_result = '符合') AS matched,
              SUM(EXISTS (SELECT 1 FROM status_history h
                          WHERE h.resume_id = r.id AND h.event = '流程變更' AND h.new_value = '已安排面試'
                            AND h.changed_at < ?)) AS interview,
              SUM(EXISTS (SELECT 1 FROM status_history h
                          WHERE h.resume_id = r.id AND h.event = '流程變更' AND h.new_value = '錄取'
                            AND h.changed_at < ?)) AS hired
            FROM resumes r
            WHERE {cohort_where}
            GROUP BY COALESCE(r.source, '未填寫')""",
        (period.hi, period.hi) + cohort_params,
    ).fetchall()
    totals = {"received": 0, "matched": 0, "interview": 0, "hired": 0}
    out = []
    for r in rows:
        counts = {
            "received": r["received"],
            "matched": r["matched"] or 0,
            "interview": r["interview"] or 0,
            "hired": r["hired"] or 0,
        }
        for key in totals:
            totals[key] += counts[key]
        out.append({"source": r["source"], **counts, "rates": _stage_rates(counts)})
    out.sort(key=lambda row: -row["received"])
    return {"total": {**totals, "rates": _stage_rates(totals)}, "by_source": out}


def report(
    conn: sqlite3.Connection,
    user_id: int,
    period: Period,
    job_ids: Optional[Sequence[int]] = None,
    compare_mode: str = "off",
    compare_start: Optional[date] = None,
) -> dict:
    """週報完整資料：畫面與 PDF 都用這一份。對比期間關閉時，對比相關欄位為 None。"""
    prev = compare_period(period, compare_mode, compare_start)
    return {
        "period": {"start": period.start.isoformat(), "end": period.end.isoformat()},
        "compare_mode": compare_mode,
        "previous_period": None if prev is None else {"start": prev.start.isoformat(), "end": prev.end.isoformat()},
        "summary": _summary(conn, user_id, period, job_ids),
        "previous_summary": None if prev is None else _summary(conn, user_id, prev, job_ids),
        "close_reasons": _close_reasons(conn, user_id, period, job_ids),
        "status_counts": _status_counts(conn, user_id, period, job_ids),
        "funnel": funnel(conn, user_id, period, job_ids),
        "previous_funnel": None if prev is None else funnel(conn, user_id, prev, job_ids),
        "sources": by_source(conn, user_id, period, job_ids),
        # 資料時間：統計查詢當下的台北時間（各狀態人數為目前狀態，需標示）
        "generated_at": datetime.now(TAIPEI).strftime("%Y-%m-%d %H:%M"),
    }
