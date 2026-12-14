# 轉介：不符合的履歷建議轉介到其他開放職缺（決定見專案記憶 n11：轉介成立後原履歷結案為「已轉介」，
# 目標職缺新增一筆 origin = 轉介 的履歷，referred_from_id 指向原履歷）。
#
# 規則：
#   - 只有不符合、未結案的履歷可以轉介；目標職缺必須開放、不是原職缺，且必要條件全部符合。
#   - 同一履歷、同一職缺只能轉介一次（資料庫 UNIQUE）。
#   - 轉介狀態由最近一次聯繫的結果決定（未回覆、求職者婉拒、求職者同意）；沒有聯繫紀錄時沒有狀態。
#   - 「轉介」只有狀態為求職者同意時才能執行：建立目標職缺的新履歷，並把原履歷結案為「已轉介」。
#   - 不 commit，由 router 決定交易範圍；權限與資料範圍由 router 先檢查。
from __future__ import annotations

import sqlite3

from backend.core import clock

from .flow import FlowError
from .matching import NO, YES, _conditions, _facts, evaluate_resume, judge

CONTACT_CHANNELS = ("電話", "Email", "其他")
CONTACT_RESULTS = ("求職者同意", "求職者婉拒", "未回覆")
CONTACT_NOTE_MAX = 500
# 轉介成立時一併複製到新履歷的內容欄位（不含流程、配對、投遞、信件與附件）
COPIED_FIELDS = (
    "source", "platform_title", "platform_code", "referrer", "name", "english_name", "email", "phone",
    "residence", "employment_status", "work_type", "expected_salary", "salary_negotiable",
    "expected_salary_amount", "available_date", "desired_location", "available_shifts", "contact_time",
    "school", "major", "degree", "graduation_year", "other_education", "experience_range",
    "experience_min_years", "certificates", "driving_license", "links", "cover_letter", "autobiography",
    "completeness", "parse_failed", "needs_manual_fill",
)
# 履歷的子表（以 resume_id 關聯），轉介成立時一併複製
CHILD_TABLES = ("work_experiences", "resume_skills", "resume_languages")


def _now() -> str:
    return clock.now_str()


def job_fit(conn: sqlite3.Connection, facts: object, job_id: int) -> dict[str, int]:
    """履歷對一個職缺的條件符合數：必要與加分各有幾項、通過幾項（只標示，不改變任何資料）。"""
    conds = _conditions(conn, job_id)
    req = [c for c in conds if c.type == "必要"]
    pref = [c for c in conds if c.type == "加分"]
    return {
        "required_pass": sum(judge(c, facts).verdict == YES for c in req),
        "required_total": len(req),
        "preferred_pass": sum(judge(c, facts).verdict == YES for c in pref),
        "preferred_total": len(pref),
    }


def eligible_target_jobs(conn: sqlite3.Connection, resume_id: int) -> list[dict[str, object]]:
    """這份履歷可以轉介的職缺：開放中、不是原職缺、必要條件全部符合。不符合轉介前提者回傳空清單。"""
    row = conn.execute(
        "SELECT job_id, match_result, closed_at FROM resumes WHERE id = ?", (resume_id,)
    ).fetchone()
    if row is None or row["closed_at"] is not None or row["match_result"] != NO:
        return []
    facts = _facts(conn, resume_id)
    out: list[dict[str, object]] = []
    for job in conn.execute("SELECT id, title FROM jobs WHERE is_open = 1 ORDER BY title"):
        if job["id"] == row["job_id"]:
            continue
        fit = job_fit(conn, facts, job["id"])
        if fit["required_total"] > 0 and fit["required_pass"] == fit["required_total"]:
            out.append({"id": job["id"], "title": job["title"], **fit})
    return out


def create_referral(conn: sqlite3.Connection, resume_id: int, target_job_id: int, operator_id: int) -> tuple[int, bool]:
    """建立轉介（狀態：未回覆）。同一職缺已有轉介時回傳既有的那一筆。回傳 (轉介 id, 是否新建立)。"""
    existing = conn.execute(
        "SELECT id FROM referrals WHERE source_resume_id = ? AND target_job_id = ?", (resume_id, target_job_id)
    ).fetchone()
    if existing is not None:
        return int(existing["id"]), False
    eligible = {int(j["id"]): str(j["title"]) for j in eligible_target_jobs(conn, resume_id)}
    if target_job_id not in eligible:
        raise FlowError(400, "INVALID_TARGET", "這個職缺不符合轉介條件（需不符合、未結案，且必要條件全部符合）")
    now = _now()
    cur = conn.execute(
        "INSERT INTO referrals (source_resume_id, target_job_id, status, created_by, created_at)"
        " VALUES (?, ?, '未回覆', ?, ?)",
        (resume_id, target_job_id, operator_id, now),
    )
    conn.execute(
        "INSERT INTO status_history (resume_id, event, source, operator_id, new_value, note, changed_at)"
        " VALUES (?, '轉介', '手動', ?, ?, '建立轉介', ?)",
        (resume_id, operator_id, eligible[target_job_id], now),
    )
    return int(cur.lastrowid), True


def _referral(conn: sqlite3.Connection, resume_id: int, referral_id: int) -> sqlite3.Row:
    ref = conn.execute(
        "SELECT id, target_job_id, status, converted_resume_id FROM referrals"
        " WHERE id = ? AND source_resume_id = ?",
        (referral_id, resume_id),
    ).fetchone()
    if ref is None:
        raise FlowError(404, "NOT_FOUND", "找不到這筆轉介")
    return ref


def add_contact(
    conn: sqlite3.Connection,
    resume_id: int,
    referral_id: int,
    channel: str,
    result: str,
    note: str | None,
    operator_id: int,
) -> dict[str, object]:
    """記錄一次聯繫求職者（管道、結果、備註）。結果同時成為轉介的目前狀態。"""
    if channel not in CONTACT_CHANNELS:
        raise FlowError(400, "INVALID_CHANNEL", "聯繫管道不正確")
    if result not in CONTACT_RESULTS:
        raise FlowError(400, "INVALID_RESULT", "聯繫結果不正確")
    clean_note = (note or "").strip() or None
    if clean_note is not None and len(clean_note) > CONTACT_NOTE_MAX:
        raise FlowError(400, "NOTE_TOO_LONG", "備註太長")
    ref = _referral(conn, resume_id, referral_id)
    if ref["converted_resume_id"] is not None:
        raise FlowError(409, "ALREADY_CONVERTED", "這筆轉介已經成立，不能再記錄聯繫")
    now = _now()
    conn.execute(
        "INSERT INTO referral_contacts (referral_id, channel, contacted_at, result, note, contacted_by)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (referral_id, channel, now, result, clean_note, operator_id),
    )
    # 轉介狀態跟著聯繫結果走：最近一次的結果就是目前狀態（求職者同意後「轉介」才可按）
    conn.execute("UPDATE referrals SET status = ? WHERE id = ?", (result, referral_id))
    conn.execute(
        "INSERT INTO status_history (resume_id, event, source, operator_id, new_value, note, changed_at)"
        " VALUES (?, '聯繫求職者', '手動', ?, ?, ?, ?)",
        (resume_id, operator_id, f"{channel}・{result}", clean_note, now),
    )
    return {"ok": True}


def convert(conn: sqlite3.Connection, resume_id: int, referral_id: int, operator_id: int) -> dict[str, object]:
    """轉介成立：只有求職者同意者可以執行。建立目標職缺的新履歷，並把原履歷結案為「已轉介」。"""
    ref = _referral(conn, resume_id, referral_id)
    if ref["converted_resume_id"] is not None:
        raise FlowError(409, "ALREADY_CONVERTED", "這筆轉介已經成立")
    if ref["status"] != "求職者同意":
        raise FlowError(409, "NOT_ACCEPTED", "求職者同意後才能轉介")

    src = conn.execute("SELECT * FROM resumes WHERE id = ?", (resume_id,)).fetchone()
    if src["closed_at"] is not None:
        raise FlowError(409, "ALREADY_CLOSED", "這份履歷已結案，不能轉介成立")
    job = conn.execute("SELECT is_open FROM jobs WHERE id = ?", (ref["target_job_id"],)).fetchone()
    if job is None or not job["is_open"]:
        raise FlowError(409, "TARGET_CLOSED", "目標職缺已關閉，不能轉介成立")

    now = _now()
    cols = ", ".join(COPIED_FIELDS)
    cur = conn.execute(
        f"INSERT INTO resumes (job_id, origin, referred_from_id, match_result, received_at, applied_at,"
        f" is_read, updated_by, {cols})"
        f" SELECT ?, '轉介', ?, '待確認', ?, ?, 0, ?, {cols} FROM resumes WHERE id = ?",
        (ref["target_job_id"], resume_id, now, now, operator_id, resume_id),
    )
    new_id = int(cur.lastrowid)
    for table in CHILD_TABLES:
        child_cols = [
            r["name"] for r in conn.execute(f"PRAGMA table_info({table})") if r["name"] not in ("id", "resume_id")
        ]
        names = ", ".join(child_cols)
        conn.execute(
            f"INSERT INTO {table} (resume_id, {names}) SELECT ?, {names} FROM {table} WHERE resume_id = ?",
            (new_id, resume_id),
        )
    # 以目標職缺的條件重新判定（新履歷尚未進入流程，會得到符合、不符合或待確認）
    evaluate_resume(conn, new_id, now=now, reevaluate=True)
    # 求職者已同意轉介、且符合目標職缺：直接進入「已聯繫」（轉介本身就是已經聯繫過求職者）。
    # 流程時間軸需要經過的階段都有紀錄，所以「待聯繫」「已聯繫」各寫一筆，時間相同
    if conn.execute("SELECT match_result FROM resumes WHERE id = ?", (new_id,)).fetchone()["match_result"] == YES:
        conn.execute(
            "UPDATE resumes SET stage = '已聯繫', updated_by = ? WHERE id = ? AND closed_at IS NULL",
            (operator_id, new_id),
        )
        conn.execute(
            "INSERT INTO status_history (resume_id, event, source, operator_id, old_value, new_value, note, changed_at)"
            " VALUES (?, '流程變更', '手動', ?, NULL, '待聯繫', '轉介成立，進入流程', ?)",
            (new_id, operator_id, now),
        )
        conn.execute(
            "INSERT INTO status_history (resume_id, event, source, operator_id, old_value, new_value, note, changed_at)"
            " VALUES (?, '流程變更', '手動', ?, '待聯繫', '已聯繫', '求職者已同意轉介，直接進入已聯繫', ?)",
            (new_id, operator_id, now),
        )
    # 原履歷結案為「已轉介」；保存結案前的配對結果與流程階段
    conn.execute(
        "UPDATE resumes SET closed_at = ?, close_reason = '已轉介', closed_by = ?, updated_by = ?,"
        " pre_close_match_result = match_result, pre_close_stage = stage WHERE id = ? AND closed_at IS NULL",
        (now, operator_id, operator_id, resume_id),
    )
    conn.execute(
        "INSERT INTO status_history (resume_id, event, source, operator_id, new_value, note, changed_at)"
        " VALUES (?, '結案', '手動', ?, '已轉介', '轉介成立', ?)",
        (resume_id, operator_id, now),
    )
    conn.execute(
        "UPDATE referrals SET converted_resume_id = ?, converted_at = ? WHERE id = ?",
        (new_id, now, referral_id),
    )
    conn.execute(
        "INSERT INTO status_history (resume_id, event, source, operator_id, new_value, note, changed_at)"
        " VALUES (?, '轉介', '手動', ?, '轉介成立', ?, ?)",
        (new_id, operator_id, f"由 #{resume_id} 轉介而來", now),
    )
    return {"converted_resume_id": new_id}
