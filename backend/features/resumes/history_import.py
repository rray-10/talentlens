# 歷史紀錄 Excel 匯入（設定 → 歷史紀錄，僅系統管理員）。人資系統沒有 API 前，以此匯入。
#
#   GET  /api/admin/candidate-history                        目前的歷史紀錄摘要
#   POST /api/admin/candidate-history/import?dry_run=true    只預覽，不寫入
#   POST /api/admin/candidate-history/import                 預覽無錯誤才寫入
#
# 寫入方式：合併，不覆蓋、不刪除。每一列依「紀錄類型＋起始日＋職缺」與既有紀錄對應（同一人＝Email 或手機相符）：
#   - 找不到 → 新增
#   - 找到且有欄位不同 → 更新那些欄位（檔案中空白的欄位不會清掉既有資料）
#   - 完全相同 → 不變
#   - 只有黑名單的列（紀錄類型空白）：同一人只會新增一筆，黑名單只會從「否」變成「是」，不會被匯入自動解除
# 檔案內同一筆應徵或任職重複出現，整批不匯入。有任何錯誤列時整批不匯入。
import io
import re
import sqlite3
from datetime import date, datetime
from typing import Any

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile
from backend.features.demo.guard import forbid_in_demo
from openpyxl import load_workbook

from backend.core.access_log import log_access
from backend.core.deps import CurrentUser, get_db, require_role
from backend.core.errors import ApiError

router = APIRouter(prefix="/admin/candidate-history", tags=["candidate-history"])

SHEET_NAME = "歷史紀錄"
HEADERS = ("Email", "手機", "姓名", "紀錄類型", "起始日", "結束日", "職缺／職稱", "面試日期", "結果", "黑名單", "備註")
KINDS = ("應徵", "任職")
OUTCOMES = ("未通過篩選", "未錄取", "錄取")
MAX_ROWS = 5000
MAX_BYTES = 2 * 1024 * 1024
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_PATTERN = re.compile(r"^09\d{8}$")


def _text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _date(value: Any) -> tuple[str | None, bool]:
    """回傳 (YYYY-MM-DD 或 None, 格式是否正確)。空白為合法的 None。"""
    if value is None or _text(value) == "":
        return None, True
    if isinstance(value, datetime):
        return value.date().isoformat(), True
    if isinstance(value, date):
        return value.isoformat(), True
    text = _text(value)
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        try:
            return date.fromisoformat(text).isoformat(), True
        except ValueError:
            return None, False
    return None, False


def parse_rows(content: bytes) -> tuple[list[dict[str, Any]], list[str]]:
    """讀取第一張表（或名為「歷史紀錄」的表）。回傳 (列, 檔案層級錯誤)。"""
    try:
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception:  # noqa: BLE001 - 任何無法開啟的檔案都回報同一訊息
        return [], ["無法讀取 Excel 檔案（請上傳 .xlsx）"]
    sheet = wb[SHEET_NAME] if SHEET_NAME in wb.sheetnames else wb.worksheets[0]
    raw = list(sheet.iter_rows(values_only=True))
    if not raw:
        return [], ["檔案是空的"]
    header = [_text(v) for v in raw[0]]
    missing = [h for h in HEADERS if h not in header]
    if missing:
        return [], [f"缺少欄位：{'、'.join(missing)}"]
    index = {h: header.index(h) for h in HEADERS}
    rows: list[dict[str, Any]] = []
    for number, cells in enumerate(raw[1:], start=2):
        values = {h: (cells[index[h]] if index[h] < len(cells) else None) for h in HEADERS}
        if all(_text(v) == "" for v in values.values()):
            continue
        rows.append({"row": number, **{h: values[h] for h in HEADERS}})
        if len(rows) > MAX_ROWS:
            return [], [f"超過 {MAX_ROWS} 列，請分批匯入"]
    if not rows:
        return [], ["沒有可匯入的資料列"]
    return rows, []


def _normalize(raw: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    errors: list[str] = []
    email = _text(raw["Email"]).lower() or None
    phone = re.sub(r"[\s\-]", "", _text(raw["手機"])) or None
    if email is None and phone is None:
        errors.append("Email 與手機至少要填一個")
    if email is not None and not EMAIL_PATTERN.match(email):
        errors.append("Email 格式不正確")
    if phone is not None and not PHONE_PATTERN.match(phone):
        errors.append("手機格式不正確（09 開頭，共 10 碼）")

    kind = _text(raw["紀錄類型"]) or None
    if kind is not None and kind not in KINDS:
        errors.append("紀錄類型只能是 應徵 或 任職（或留空）")
    blacklist_text = _text(raw["黑名單"]) or "否"
    if blacklist_text not in ("是", "否"):
        errors.append("黑名單只能是 是 或 否")
    blacklisted = 1 if blacklist_text == "是" else 0

    start, start_ok = _date(raw["起始日"])
    end, end_ok = _date(raw["結束日"])
    interview, interview_ok = _date(raw["面試日期"])
    if not start_ok or not end_ok or not interview_ok:
        errors.append("日期格式請用 YYYY-MM-DD")
    job_title = _text(raw["職缺／職稱"]) or None
    outcome = _text(raw["結果"]) or None
    if outcome is not None and outcome not in OUTCOMES:
        errors.append("結果只能是 未通過篩選、未錄取、錄取（或留空）")

    if kind is None:
        if blacklisted == 0:
            errors.append("沒有紀錄類型時，黑名單必須為「是」（否則沒有可匯入的內容）")
        if any(v is not None for v in (start, end, interview, outcome, job_title)):
            errors.append("沒有紀錄類型時，只能填 Email、手機、姓名與黑名單")
    elif kind == "應徵":
        if start is None:
            errors.append("應徵需要起始日（應徵日）")
        if job_title is None:
            errors.append("應徵需要職缺名稱")
        if end is not None:
            errors.append("應徵不需要結束日")
        if interview is not None and start is not None and interview < start:
            errors.append("面試日期不可早於應徵日")
    else:  # 任職
        if start is None:
            errors.append("任職需要起始日")
        if job_title is None:
            errors.append("任職需要職稱")
        if interview is not None or outcome is not None:
            errors.append("任職不需要面試日期與結果")
        if end is not None and start is not None and end < start:
            errors.append("結束日不可早於起始日")

    return {
        "email": email,
        "phone": phone,
        "name": _text(raw["姓名"]) or None,
        "kind": kind,
        "start_on": start,
        "end_on": end,
        "job_title": job_title,
        "interview_on": interview,
        "outcome": outcome,
        "blacklisted": blacklisted,
        "note": _text(raw["備註"]) or None,
    }, errors


MERGED_FIELDS = (
    ("email", "Email"),
    ("phone", "手機"),
    ("name", "姓名"),
    ("end_on", "結束日"),
    ("interview_on", "面試日期"),
    ("outcome", "結果"),
    ("note", "備註"),
)


def _find_existing(conn: sqlite3.Connection, data: dict[str, Any]) -> sqlite3.Row | None:
    """依紀錄類型、起始日、職缺找到既有的同一筆（同一人＝Email 或手機相符）。"""
    return conn.execute(
        "SELECT * FROM candidate_history WHERE kind IS ? AND start_on IS ? AND job_title IS ?"
        " AND ((? IS NOT NULL AND email = ?) OR (? IS NOT NULL AND phone = ?)) ORDER BY id LIMIT 1",
        (data["kind"], data["start_on"], data["job_title"], data["email"], data["email"], data["phone"], data["phone"]),
    ).fetchone()


def _person_blacklisted(conn: sqlite3.Connection, data: dict[str, Any]) -> bool:
    return conn.execute(
        "SELECT 1 FROM candidate_history WHERE blacklisted = 1"
        " AND ((? IS NOT NULL AND email = ?) OR (? IS NOT NULL AND phone = ?)) LIMIT 1",
        (data["email"], data["email"], data["phone"], data["phone"]),
    ).fetchone() is not None


def validate(conn: sqlite3.Connection, rows: list[dict[str, Any]]) -> dict[str, Any]:
    """逐列檢查，並與既有紀錄比對，標出新增、更新、不變。"""
    checked: list[dict[str, Any]] = []
    for raw in rows:
        data, errors = _normalize(raw)
        checked.append({"row": raw["row"], "data": data, "error": "；".join(errors) or None,
                        "action": None, "changes": [], "warning": None})

    # 檔案內重複：同一人同一紀錄類型、起始日、職缺出現兩次，整批不匯入
    seen: list[tuple[dict[str, Any], int]] = []
    for item in checked:
        data = item["data"]
        if item["error"] is not None or data["kind"] is None:
            continue
        for other, other_row in seen:
            same_record = (other["kind"], other["start_on"], other["job_title"]) == (
                data["kind"], data["start_on"], data["job_title"])
            same_person = (data["email"] is not None and other["email"] == data["email"]) or (
                data["phone"] is not None and other["phone"] == data["phone"])
            if same_record and same_person:
                item["error"] = f"與第 {other_row} 列重複（同一人、同一筆紀錄）"
                break
        if item["error"] is None:
            seen.append((data, item["row"]))

    # 黑名單以人為單位：檔案中有「是」的人，匯入後全部列都會命中
    file_blacklisted = {k for item in checked if item["error"] is None and item["data"]["blacklisted"] == 1
                        for k in (item["data"]["email"], item["data"]["phone"]) if k}

    counts = {"新增": 0, "更新": 0, "不變": 0, "錯誤": 0}
    for item in checked:
        data = item["data"]
        if item["error"] is not None:
            item["action"] = "錯誤"
            counts["錯誤"] += 1
            continue
        existing = _find_existing(conn, data) if data["kind"] is not None else _blank_kind_existing(conn, data)
        if existing is None:
            item["action"] = "新增"
            item["changes"] = ["新增紀錄"]
        else:
            changes = [label for field, label in MERGED_FIELDS
                       if data[field] not in (None, "") and existing[field] != data[field]]
            if data["blacklisted"] == 1 and not existing["blacklisted"]:
                changes.append("加入黑名單")
            item["action"] = "更新" if changes else "不變"
            item["changes"] = changes
        counts[item["action"]] += 1
        if data["blacklisted"] == 0 and _person_blacklisted(conn, data):
            item["warning"] = "此人目前在黑名單中，匯入不會解除黑名單，請在系統中另行處理"

    return {
        "rows": checked,
        "summary": {
            "rows": len(checked),
            "errors": counts["錯誤"],
            "added": counts["新增"],
            "updated": counts["更新"],
            "unchanged": counts["不變"],
            "match_keys": len({k for item in checked for k in (item["data"]["email"], item["data"]["phone"]) if k}),
            "blacklisted_keys": len(file_blacklisted),
            "warnings": sum(1 for item in checked if item["warning"]),
        },
    }


def _blank_kind_existing(conn: sqlite3.Connection, data: dict[str, Any]) -> sqlite3.Row | None:
    """只有黑名單的列：同一人已有一筆沒有紀錄類型的列就視為同一筆。"""
    return conn.execute(
        "SELECT * FROM candidate_history WHERE kind IS NULL"
        " AND ((? IS NOT NULL AND email = ?) OR (? IS NOT NULL AND phone = ?)) ORDER BY id LIMIT 1",
        (data["email"], data["email"], data["phone"], data["phone"]),
    ).fetchone()


def store(conn: sqlite3.Connection, checked: list[dict[str, Any]], operator_id: int) -> dict[str, int]:
    """合併寫入：新增、更新有差異的欄位；不刪除任何既有資料。不 commit。"""
    counts = {"新增": 0, "更新": 0}
    file_blacklisted = {k for item in checked if item["error"] is None and item["data"]["blacklisted"] == 1
                        for k in (item["data"]["email"], item["data"]["phone"]) if k}
    for item in checked:
        data = item["data"]
        if item["error"] is not None or item["action"] == "不變":
            continue
        blacklisted = 1 if data["blacklisted"] == 1 else 0
        if item["action"] == "新增":
            conn.execute(
                "INSERT INTO candidate_history (email, phone, name, kind, start_on, end_on, job_title, interview_on,"
                " outcome, blacklisted, note, imported_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (data["email"], data["phone"], data["name"], data["kind"], data["start_on"], data["end_on"],
                 data["job_title"], data["interview_on"], data["outcome"], blacklisted, data["note"], operator_id),
            )
            counts["新增"] += 1
        else:
            existing = _find_existing(conn, data) if data["kind"] is not None else _blank_kind_existing(conn, data)
            assignments, values = [], []
            for field, _label in MERGED_FIELDS:
                if data[field] not in (None, "") and existing[field] != data[field]:
                    assignments.append(f"{field} = ?")
                    values.append(data[field])
            if blacklisted and not existing["blacklisted"]:
                assignments.append("blacklisted = 1")
            if assignments:
                conn.execute(f"UPDATE candidate_history SET {', '.join(assignments)}, imported_by = ? WHERE id = ?",
                             [*values, operator_id, existing["id"]])
            counts["更新"] += 1
    # 檔案中標為黑名單的人，其既有的所有列也一併命中
    for key in file_blacklisted:
        conn.execute(
            "UPDATE candidate_history SET blacklisted = 1 WHERE blacklisted = 0"
            " AND (email = ? OR phone = ?)", (key, key))
    return counts


@router.get("")
def summary(
    conn: sqlite3.Connection = Depends(get_db),
    user: CurrentUser = Depends(require_role("admin")),
) -> dict[str, Any]:
    row = conn.execute(
        "SELECT count(*) AS rows, max(imported_at) AS imported_at FROM candidate_history"
    ).fetchone()
    return {"rows": row["rows"], "imported_at": row["imported_at"]}


@router.post("/import", dependencies=[Depends(forbid_in_demo)])
def import_history(
    request: Request,
    file: UploadFile = File(...),
    dry_run: bool = Query(default=True),
    user: CurrentUser = Depends(require_role("admin")),
    conn: sqlite3.Connection = Depends(get_db),
) -> dict[str, Any]:
    content = file.file.read(MAX_BYTES + 1)  # 同步讀取：資料庫連線與請求在同一執行緒
    if len(content) > MAX_BYTES:
        raise ApiError(400, "FILE_TOO_LARGE", "檔案超過 2 MB")
    rows, file_errors = parse_rows(content)
    if file_errors:
        raise ApiError(400, "INVALID_FILE", file_errors[0])
    result = validate(conn, rows)
    result.update(dry_run=dry_run, imported=False)
    if dry_run:
        return result
    if result["summary"]["errors"]:
        raise ApiError(400, "VALIDATION_ERROR", "有錯誤列，整批未匯入；請修正後重新上傳")
    counts = store(conn, result["rows"], user.id)
    log_access(conn, "history_import", user_id=user.id, target_type="candidate_history", target_id=None,
               ip=request.client.host if request.client else None)
    conn.commit()
    result.update(imported=True, added=counts["新增"], updated=counts["更新"])
    return result
