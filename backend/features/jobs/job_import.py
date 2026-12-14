# 職缺 Excel 匯入（P07）：主管提供的徵才資料，一次新增多個職缺與其條件
#
# 與職缺條件共用同一個上傳端點（POST /api/admin/job-conditions/import），依標題列判斷：
# 有「部門」「招募負責人」「用人主管」欄就是職缺表，由這裡處理；否則是條件表（conditions.py）。
#
# 欄位（第一列為標題，順序不限）：
#   必要：職缺、部門、招募負責人、用人主管（名稱須與系統中啟用的部門、帳號相同）
#   可留空：類型（正職／兼職／實習）、用人量、開缺日、狀態（開放／關閉，空白視為開放）、
#           必要條件、加分條件（格子內每行一條「種類：內容」，例如「學歷：大學以上」）
# 系統已有同名職缺：職缺的基本資料不動，只更新條件——
#   必要條件、加分條件各自看：有填的那一欄整欄取代（舊條件停用、保留歷史），空白的那一欄不動；
#   兩欄都空白就整列略過。條件有更新的職缺，會重新判定其未結案的履歷。
# 有任何錯誤列：整批不匯入。
import io
import re
import sqlite3
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple

from backend.core import clock
from backend.core.access_log import log_access
from backend.features.jobs.conditions import KINDS, _parse_content
from backend.features.jobs.service import MAX_TITLE

REQUIRED_HEADERS = ("職缺", "部門", "招募負責人", "用人主管")
OPTIONAL_HEADERS = ("類型", "用人量", "開缺日", "狀態", "必要條件", "加分條件")
CONDITION_COLUMNS = (("必要條件", "必要"), ("加分條件", "加分"))
EMPLOYMENT_TYPES = ("正職", "兼職", "實習")
STATUSES = {"": 1, "開放": 1, "關閉": 0}
RESULT_TEXT = {"update": "已有職缺，更新條件", "skipped": "已有職缺，條件空白，略過"}


def is_job_sheet(header: List[str]) -> bool:
    """標題列有部門、招募負責人、用人主管，就是職缺表。"""
    return all(h in header for h in ("部門", "招募負責人", "用人主管"))


def text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (datetime, date)):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def parse_rows(rows: List[tuple]) -> Tuple[List[Dict[str, Any]], Optional[str]]:
    """rows 為整張工作表（含標題列）。回傳 (列資料, 檔案層級錯誤)。"""
    header = [text(c) for c in rows[0]]
    missing = [h for h in REQUIRED_HEADERS if h not in header]
    if missing:
        return [], f"缺少欄位：{'、'.join(missing)}"
    index = {h: header.index(h) for h in REQUIRED_HEADERS + OPTIONAL_HEADERS if h in header}
    data = []
    for number, row in enumerate(rows[1:], start=2):
        if all(text(c) == "" for c in row):
            continue
        item: Dict[str, Any] = {"row": number}
        for h in REQUIRED_HEADERS + OPTIONAL_HEADERS:
            pos = index.get(h)
            item[h] = text(row[pos]) if pos is not None and pos < len(row) else ""
        data.append(item)
    return data, None


def _parse_date(raw: str) -> Optional[str]:
    m = re.match(r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$", raw)
    if not m:
        return None
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat()
    except ValueError:
        return None


def _parse_conditions(cell: str, type_: str) -> Tuple[List[Dict[str, Any]], Optional[str]]:
    """格子內每行一條「種類：內容」。回傳 (條件, 錯誤)。"""
    out = []
    for line in cell.splitlines():
        line = line.strip()
        if line == "":
            continue
        kind, sep, content = line.replace(":", "：").partition("：")
        kind, content = kind.strip(), content.strip()
        if not sep:
            return [], f"{type_}條件「{line}」請寫成「種類：內容」，例如「學歷：大學以上」"
        if kind not in KINDS:
            return [], f"{type_}條件的種類不正確：{kind}（可用：{'、'.join(KINDS)}）"
        operator, value, unit, error = _parse_content(kind, content)
        if error:
            return [], f"{type_}條件：{error}"
        out.append({"type": type_, "kind": kind, "operator": operator, "value": value, "unit": unit, "raw": content})
    return out, None


def _names(conn: sqlite3.Connection, sql: str) -> Dict[str, List[int]]:
    out: Dict[str, List[int]] = {}
    for r in conn.execute(sql):
        out.setdefault(r[1], []).append(r[0])
    return out


def _resolve(names: Dict[str, List[int]], name: str, label: str) -> Tuple[Optional[int], Optional[str]]:
    if name == "":
        return None, f"{label}不可空白"
    ids = names.get(name, [])
    if not ids:
        return None, f"找不到啟用中的{label}「{name}」"
    if len(ids) > 1:
        return None, f"有多個同名的{label}「{name}」，請聯絡系統管理員"
    return ids[0], None


def validate(conn: sqlite3.Connection, rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """每列加上 status（可匯入／略過／錯誤）、error 與要寫入的值。一列只回報第一個錯誤。"""
    existing = {r[0]: r[1] for r in conn.execute("SELECT title, id FROM jobs")}
    departments = _names(conn, "SELECT id, name FROM departments WHERE is_active = 1")
    recruiters = _names(conn, "SELECT id, name FROM users WHERE role = 'recruiter' AND is_active = 1")
    managers = _names(conn, "SELECT id, name FROM users WHERE role = 'manager' AND is_active = 1")
    seen: set = set()
    out = []
    for item in rows:
        title = item["職缺"]
        if title and title in existing:
            out.append(_existing_row(item, existing[title], seen))
            seen.add(title)
            continue
        v: Dict[str, Any] = {}
        conditions: List[Dict[str, Any]] = []
        error: Optional[str] = None
        if title == "":
            error = "職缺不可空白"
        elif len(title) > MAX_TITLE:
            error = f"職缺名稱最多 {MAX_TITLE} 字"
        elif title in seen:
            error = f"檔案中重複的職缺「{title}」"
        if error is None:
            v["department_id"], error = _resolve(departments, item["部門"], "部門")
        if error is None:
            v["recruiter_id"], error = _resolve(recruiters, item["招募負責人"], "招募負責人")
        if error is None:
            v["hiring_manager_id"], error = _resolve(managers, item["用人主管"], "用人主管")
        if error is None:
            if item["類型"] not in ("",) + EMPLOYMENT_TYPES:
                error = "類型只能是「正職」「兼職」「實習」或空白"
            v["employment_type"] = item["類型"] or None
        if error is None:
            raw = item["用人量"]
            if raw != "" and not (raw.isdigit() and int(raw) >= 1):
                error = "用人量請填 1 以上的整數"
            v["headcount"] = int(raw) if raw.isdigit() else None
        if error is None:
            raw = item["開缺日"]
            v["opened_at"] = _parse_date(raw) if raw else None
            if raw and v["opened_at"] is None:
                error = "開缺日格式請用 2026-12-01"
        if error is None:
            if item["狀態"] not in STATUSES:
                error = "狀態只能是「開放」「關閉」或空白"
            v["is_open"] = STATUSES.get(item["狀態"], 1)
        for column, type_ in CONDITION_COLUMNS:
            if error is None:
                parsed, error = _parse_conditions(item[column], type_)
                conditions.extend(parsed)
        if title:
            seen.add(title)
        ok = error is None
        out.append({**item, "status": "valid" if ok else "error", "error": error,
                    "values": v if ok else None, "conditions": conditions if ok else []})
    return out


def _existing_row(item: Dict[str, Any], job_id: int, seen: set) -> Dict[str, Any]:
    """已有的職缺：基本資料欄位不檢查也不寫入，只看兩個條件欄。"""
    if item["職缺"] in seen:
        return {**item, "status": "error", "error": f"檔案中重複的職缺「{item['職缺']}」", "conditions": []}
    conditions: List[Dict[str, Any]] = []
    for column, type_ in CONDITION_COLUMNS:
        parsed, error = _parse_conditions(item[column], type_)
        if error:
            return {**item, "status": "error", "error": error, "conditions": []}
        conditions.extend(parsed)
    replace = [type_ for column, type_ in CONDITION_COLUMNS if item[column].strip()]
    status = "update" if replace else "skipped"
    return {**item, "status": status, "error": None, "job_id": job_id, "replace": replace, "conditions": conditions}


def public_rows(checked: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [
        {
            "row": r["row"], "title": r["職缺"], "employment_type": r["類型"], "headcount": r["用人量"],
            "department": r["部門"], "recruiter": r["招募負責人"], "hiring_manager": r["用人主管"],
            "required": r["必要條件"], "preferred": r["加分條件"], "opened_at": r["開缺日"],
            "status": r["狀態"] or "開放", "error": r["error"],
            "result": RESULT_TEXT.get(r["status"]),
        }
        for r in checked
    ]


def summary(checked: List[Dict[str, Any]]) -> Dict[str, int]:
    count = {"valid": 0, "updated": 0, "errors": 0, "skipped": 0}
    for r in checked:
        count[{"valid": "valid", "update": "updated", "error": "errors", "skipped": "skipped"}[r["status"]]] += 1
    return count


def store_jobs(conn: sqlite3.Connection, checked: List[Dict[str, Any]], file_name: str,
               actor_id: int, ip: Optional[str]) -> Tuple[int, int, int]:
    """新增職缺、更新已有職缺的條件。回傳 (新增職缺數, 更新條件的職缺數, 重新判定的履歷數)。
    不 commit，由呼叫端決定交易範圍。"""
    from backend.features.resumes.matching import evaluate_job

    work = [r for r in checked if r["status"] in ("valid", "update")]
    condition_count = sum(len(r["conditions"]) for r in work)
    batch_id = None
    if condition_count:  # 沒有任何條件就不建立條件批次
        batch_id = conn.execute(
            "INSERT INTO job_condition_batches (file_name, uploaded_by, uploaded_at, row_count) VALUES (?, ?, ?, ?)",
            (file_name, actor_id, clock.now_str(), condition_count),
        ).lastrowid
    created = updated = 0
    updated_ids = []
    for r in work:
        if r["status"] == "valid":
            v = r["values"]
            job_id = conn.execute(
                "INSERT INTO jobs (title, department_id, recruiter_id, hiring_manager_id, is_open,"
                " employment_type, headcount, opened_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (r["職缺"], v["department_id"], v["recruiter_id"], v["hiring_manager_id"], v["is_open"],
                 v["employment_type"], v["headcount"], v["opened_at"]),
            ).lastrowid
            log_access(conn, "job_create", user_id=actor_id, target_type="job", target_id=job_id, ip=ip)
            created += 1
        else:
            job_id = r["job_id"]
            for type_ in r["replace"]:  # 只取代有填的那一欄；空白的欄不動
                conn.execute(
                    "UPDATE job_conditions SET is_active = 0 WHERE job_id = ? AND type = ? AND is_active = 1",
                    (job_id, type_),
                )
            log_access(conn, "job_update", user_id=actor_id, target_type="job", target_id=job_id, ip=ip)
            updated += 1
            updated_ids.append(job_id)
        for c in r["conditions"]:
            conn.execute(
                "INSERT INTO job_conditions (job_id, type, kind, operator, value, unit, raw_text, import_batch_id, source_row)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (job_id, c["type"], c["kind"], c["operator"], c["value"], c["unit"], c["raw"], batch_id, r["row"]),
            )
    re_evaluated = sum(evaluate_job(conn, job_id) for job_id in updated_ids)
    return created, updated, re_evaluated
