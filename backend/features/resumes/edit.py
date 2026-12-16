# 履歷人工編輯（P04）：人資可以補齊或修正解析的欄位，一次儲存。
#
# 規則（與確認結果一致）：
#   - 可編輯：基本資料、求職條件、學歷、經歷（總年資、工作經歷）、能力（技能、語文能力）、證照、駕照、個人連結、其他進修。
#     自傳、求職信、來源、應徵職缺、配對結果、流程與時間不能編輯。
#   - 允許修改已有的值。結案後唯讀（需先還原）。
#   - 人工修改過的欄位記在 resume_manual_fields；重新匯入時不覆蓋，會記在 resume_import_conflicts。
#   - 儲存後只重新判定「尚未進入流程」的履歷，已進入流程的不會因此改流程。
#   - 所有必要欄位補齊後，自動清除「解析失敗」。
#   - 一次儲存只寫入一筆存取紀錄（resume_edit），不記錄欄位內容。
#
# 注意：這些函式不 commit，由 router 決定交易範圍；權限與資料範圍由 router 先檢查。
from __future__ import annotations

import json
import re
import sqlite3
from typing import Any

from .flow import FlowError

SCALAR_FIELDS = (
    "name", "english_name", "email", "phone", "residence", "employment_status", "work_type",
    "expected_salary", "available_date", "desired_location", "available_shifts", "contact_time",
    "school", "major", "degree", "graduation_year", "other_education", "experience_range",
    "certificates", "driving_license", "links",
)
LIST_FIELDS = ("work_experiences", "skills", "languages")
ALL_FIELDS = SCALAR_FIELDS + LIST_FIELDS
WORK_TYPES = ("正職", "兼職", "實習")
MAX_TEXT = 1000
MAX_SHORT = 100
MAX_ITEMS = 30

SHORT_FIELDS = {"name", "english_name", "phone", "work_type", "graduation_year", "employment_status",
                "expected_salary", "available_date", "experience_range", "major", "degree", "school"}
MONTH_PATTERN = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _invalid(field: str, message: str) -> FlowError:
    return FlowError(400, "INVALID_FIELD", f"{field}：{message}")


def _text(value: Any, field: str, limit: int) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise _invalid(field, "格式不正確")
    text = value.strip()
    if len(text) > limit:
        raise _invalid(field, f"不可超過 {limit} 字")
    return text or None


def _month(value: Any, field: str) -> str | None:
    text = _text(value, field, 7)
    if text is None:
        return None
    if not MONTH_PATTERN.match(text):
        raise _invalid(field, "請用 YYYY-MM 格式")
    return text


def _work_list(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        raise _invalid("工作經歷", "格式不正確")
    if len(value) > MAX_ITEMS:
        raise _invalid("工作經歷", f"最多 {MAX_ITEMS} 筆")
    out = []
    for item in value:
        if not isinstance(item, dict):
            raise _invalid("工作經歷", "格式不正確")
        company = _text(item.get("company"), "工作經歷", MAX_SHORT)
        title = _text(item.get("title"), "工作經歷", MAX_SHORT)
        if company is None and title is None:
            continue  # 完全空白的一列不存
        start = _month(item.get("start_month"), "工作經歷的起始月")
        is_current = bool(item.get("is_current"))
        end = None if is_current else _month(item.get("end_month"), "工作經歷的結束月")
        if start and end and end < start:
            raise _invalid("工作經歷", "結束月不可早於起始月")
        out.append({
            "company": company, "title": title, "start_month": start, "end_month": end,
            "is_current": int(is_current),
            "industry": _text(item.get("industry"), "工作經歷", MAX_SHORT),
            "company_size": _text(item.get("company_size"), "工作經歷", MAX_SHORT),
            "description": _text(item.get("description"), "工作經歷", MAX_TEXT),
        })
    return out


def _skill_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        raise _invalid("技能", "格式不正確")
    out: list[str] = []
    for item in value:
        skill = _text(item, "技能", 50)
        if skill is not None and skill not in out:
            out.append(skill)
    if len(out) > 50:
        raise _invalid("技能", "最多 50 項")
    return out


def _language_list(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        raise _invalid("語文能力", "格式不正確")
    if len(value) > MAX_ITEMS:
        raise _invalid("語文能力", f"最多 {MAX_ITEMS} 筆")
    out = []
    for item in value:
        if not isinstance(item, dict):
            raise _invalid("語文能力", "格式不正確")
        language = _text(item.get("language"), "語文能力", 50)
        if language is None:
            continue
        out.append({
            "language": language,
            "listening": _text(item.get("listening"), "語文能力", 20),
            "speaking": _text(item.get("speaking"), "語文能力", 20),
            "reading": _text(item.get("reading"), "語文能力", 20),
            "writing": _text(item.get("writing"), "語文能力", 20),
        })
    return out


def normalize(field: str, value: Any) -> Any:
    """檢查並整理單一欄位的值；不合法拋出 400。"""
    if field == "email":
        email = _text(value, field, 254)
        if email is None:
            return None
        email = email.lower()
        if not EMAIL_PATTERN.match(email):
            raise _invalid(field, "Email 格式不正確")
        return email
    if field == "phone":
        phone = _text(value, field, 20)
        if phone is None:
            return None
        phone = re.sub(r"[\s\-]", "", phone)
        if not (phone.isdigit() and phone.startswith("0") and 9 <= len(phone) <= 10):
            raise _invalid(field, "手機格式不正確（0 開頭，9 到 10 碼數字）")
        return phone
    if field == "work_type":
        work_type = _text(value, field, 10)
        if work_type is not None and work_type not in WORK_TYPES:
            raise _invalid(field, "只能是 正職、兼職或實習")
        return work_type
    if field == "graduation_year":
        if value is None or value == "":
            return None
        try:
            year = int(value)
        except (TypeError, ValueError):
            raise _invalid(field, "請填寫年份（數字）") from None
        if not 1950 <= year <= 2100:
            raise _invalid(field, "年份超出範圍")
        return year
    if field == "work_experiences":
        return _work_list(value)
    if field == "skills":
        return _skill_list(value)
    if field == "languages":
        return _language_list(value)
    return _text(value, field, MAX_SHORT if field in SHORT_FIELDS else MAX_TEXT)


def leading_years(experience_range: str | None) -> int | None:
    """總年資文字（例如「3~4年」）的下限年數；無法解析為 None。與匯入的 experience_min_years 一致。"""
    if not experience_range:
        return None
    match = re.match(r"\s*(\d+)", experience_range)
    return int(match.group(1)) if match else None


def _current_list(conn: sqlite3.Connection, resume_id: int, field: str) -> list[Any]:
    if field == "work_experiences":
        rows = conn.execute(
            "SELECT company, title, start_month, end_month, is_current, industry, company_size, description"
            " FROM work_experiences WHERE resume_id = ? ORDER BY id", (resume_id,)).fetchall()
        return [{**dict(r), "is_current": int(r["is_current"])} for r in rows]
    if field == "skills":
        return [r[0] for r in conn.execute(
            "SELECT skill FROM resume_skills WHERE resume_id = ? ORDER BY rowid", (resume_id,))]
    rows = conn.execute(
        "SELECT language, listening, speaking, reading, writing FROM resume_languages WHERE resume_id = ? ORDER BY rowid",
        (resume_id,)).fetchall()
    return [dict(r) for r in rows]


def current_value(conn: sqlite3.Connection, resume_id: int, field: str) -> Any:
    if field in LIST_FIELDS:
        return _current_list(conn, resume_id, field)
    row = conn.execute(f"SELECT {field} FROM resumes WHERE id = ?", (resume_id,)).fetchone()
    return row[0]


def _same(a: Any, b: Any) -> bool:
    if a in (None, "") and b in (None, ""):
        return True
    return json.dumps(a, ensure_ascii=False, sort_keys=True) == json.dumps(b, ensure_ascii=False, sort_keys=True)


def apply_values(conn: sqlite3.Connection, resume_id: int, values: dict[str, Any], operator_id: int | None) -> None:
    """寫入已整理過的值（不做權限與流程判斷，也不改人工修改標記）。"""
    scalars = {f: v for f, v in values.items() if f in SCALAR_FIELDS}
    if "experience_range" in scalars:
        scalars["experience_min_years"] = leading_years(scalars["experience_range"])
    if scalars:
        assignments = ", ".join(f"{f} = ?" for f in scalars)
        conn.execute(f"UPDATE resumes SET {assignments}, updated_by = ? WHERE id = ?",
                     (*scalars.values(), operator_id, resume_id))
    if "work_experiences" in values:
        conn.execute("DELETE FROM work_experiences WHERE resume_id = ?", (resume_id,))
        for w in values["work_experiences"]:
            conn.execute(
                "INSERT INTO work_experiences (resume_id, company, title, start_month, end_month, is_current,"
                " industry, company_size, description) VALUES (?,?,?,?,?,?,?,?,?)",
                (resume_id, w["company"], w["title"], w["start_month"], w["end_month"], w["is_current"],
                 w["industry"], w["company_size"], w["description"]))
    if "skills" in values:
        conn.execute("DELETE FROM resume_skills WHERE resume_id = ?", (resume_id,))
        conn.executemany("INSERT INTO resume_skills (resume_id, skill) VALUES (?, ?)",
                         [(resume_id, s) for s in values["skills"]])
    if "languages" in values:
        conn.execute("DELETE FROM resume_languages WHERE resume_id = ?", (resume_id,))
        for lang in values["languages"]:
            conn.execute(
                "INSERT INTO resume_languages (resume_id, language, listening, speaking, reading, writing)"
                " VALUES (?,?,?,?,?,?)",
                (resume_id, lang["language"], lang["listening"], lang["speaking"], lang["reading"], lang["writing"]))


def manual_fields(conn: sqlite3.Connection, resume_id: int) -> list[str]:
    return [r[0] for r in conn.execute(
        "SELECT field FROM resume_manual_fields WHERE resume_id = ? ORDER BY field", (resume_id,))]


def conflicts(conn: sqlite3.Connection, resume_id: int) -> list[dict[str, Any]]:
    return [
        {"field": r["field"], "value": json.loads(r["imported_value"]) if r["imported_value"] is not None else None}
        for r in conn.execute(
            "SELECT field, imported_value FROM resume_import_conflicts WHERE resume_id = ? ORDER BY field",
            (resume_id,))
    ]


def record_conflict(conn: sqlite3.Connection, resume_id: int, field: str, value: Any) -> None:
    """重新匯入時被保留的值：同一欄位只保留最新的一筆。"""
    conn.execute(
        "INSERT OR REPLACE INTO resume_import_conflicts (resume_id, field, imported_value, created_at)"
        " VALUES (?, ?, ?, datetime('now','+8 hours'))",
        (resume_id, field, json.dumps(value, ensure_ascii=False)))


def _mark_manual(conn: sqlite3.Connection, resume_id: int, fields: list[str], operator_id: int | None) -> None:
    conn.executemany(
        "INSERT OR REPLACE INTO resume_manual_fields (resume_id, field, edited_by, edited_at)"
        " VALUES (?, ?, ?, datetime('now','+8 hours'))",
        [(resume_id, f, operator_id) for f in fields])
    conn.execute(f"DELETE FROM resume_import_conflicts WHERE resume_id = ? AND field IN ({','.join('?' for _ in fields)})",
                 (resume_id, *fields))


def refresh_completeness(conn: sqlite3.Connection, resume_id: int) -> None:
    """依完整性規則（A10）更新「履歷資料不完整」旗標（parse_failed）。
    不完整者旗標為 1；完整者清除旗標，並依來源補上完整度。"""
    from backend.features.resumes.detail import missing_fields

    row = conn.execute("SELECT * FROM resumes WHERE id = ?", (resume_id,)).fetchone()
    if row is None:
        return
    incomplete = bool(missing_fields(dict(row)))
    if bool(row["parse_failed"]) == incomplete:
        return
    if incomplete:
        # 資料表規定：解析失敗時完整度為空
        conn.execute("UPDATE resumes SET parse_failed = 1, completeness = NULL WHERE id = ?", (resume_id,))
    else:
        completeness = "部分" if row["source"] in ("小雞上工", "其他（待確認）") else "完整"
        conn.execute("UPDATE resumes SET parse_failed = 0, completeness = ? WHERE id = ?",
                     (completeness, resume_id))


def after_save(conn: sqlite3.Connection, resume_id: int) -> None:
    """儲存後：更新完整性旗標，再判定尚未進入流程的履歷（未齊全者不判定）。不改已進入流程的履歷。"""
    from backend.features.resumes.matching import evaluate_resume

    refresh_completeness(conn, resume_id)
    row = conn.execute("SELECT stage, closed_at FROM resumes WHERE id = ?", (resume_id,)).fetchone()
    if row["closed_at"] is None and row["stage"] is None:
        evaluate_resume(conn, resume_id, reevaluate=True)


def save(conn: sqlite3.Connection, resume_id: int, changes: dict[str, Any], operator_id: int) -> dict[str, Any]:
    """一次儲存多個欄位。沒有實際變動時不寫入。回傳 {"changed": [...]}。"""
    closed = conn.execute("SELECT closed_at FROM resumes WHERE id = ?", (resume_id,)).fetchone()["closed_at"]
    if closed is not None:
        raise FlowError(409, "ALREADY_CLOSED", "已結案的履歷不能編輯，請先還原")
    unknown = [f for f in changes if f not in ALL_FIELDS]
    if unknown:
        raise FlowError(400, "INVALID_FIELD", "這個欄位不能編輯")
    normalized = {f: normalize(f, v) for f, v in changes.items()}
    changed = [f for f in normalized if not _same(normalized[f], current_value(conn, resume_id, f))]
    if not changed:
        return {"changed": []}
    values = {f: normalized[f] for f in changed}
    apply_values(conn, resume_id, values, operator_id)
    _mark_manual(conn, resume_id, changed, operator_id)
    after_save(conn, resume_id)
    return {"changed": changed}


def apply_conflict(conn: sqlite3.Connection, resume_id: int, field: str, operator_id: int) -> None:
    """執意覆蓋：套用重新匯入時保留的值，該欄位改回由匯入管理（不再是人工修改）。"""
    row = conn.execute("SELECT imported_value FROM resume_import_conflicts WHERE resume_id = ? AND field = ?",
                       (resume_id, field)).fetchone()
    if row is None:
        raise FlowError(404, "NOT_FOUND", "沒有待覆蓋的匯入值")
    closed = conn.execute("SELECT closed_at FROM resumes WHERE id = ?", (resume_id,)).fetchone()["closed_at"]
    if closed is not None:
        raise FlowError(409, "ALREADY_CLOSED", "已結案的履歷不能覆蓋，請先還原")
    value = json.loads(row["imported_value"]) if row["imported_value"] is not None else None
    apply_values(conn, resume_id, {field: value}, operator_id)
    conn.execute("DELETE FROM resume_manual_fields WHERE resume_id = ? AND field = ?", (resume_id, field))
    conn.execute("DELETE FROM resume_import_conflicts WHERE resume_id = ? AND field = ?", (resume_id, field))
    after_save(conn, resume_id)
