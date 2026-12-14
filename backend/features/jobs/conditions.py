# 職缺條件 Excel 匯入（P07，線框：條件種類與欄位對應以線框為準）
#
#   POST /api/admin/job-conditions/import?dry_run=true   只預覽，不寫入
#   POST /api/admin/job-conditions/import                預覽無錯誤才寫入（有錯誤列整批不匯入）
#
# Excel 欄位（第一列為標題，順序不限）：職缺、類型（必要／加分）、條件種類、條件內容
# 條件種類：學歷、技能關鍵字、語言、證照、工作年資、期望薪資、可配合排班、自由文字
# 寫入方式：同一批次中出現的職缺，舊的條件設為停用（保留歷史），新的條件寫入同一個批次。
import io
import re
import sqlite3
from typing import Any

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile
from openpyxl import load_workbook

from backend.core import clock
from backend.core.access_log import log_access
from backend.core.deps import CurrentUser, get_db, require_role
from backend.core.errors import ApiError

router = APIRouter(prefix="/admin/job-conditions", tags=["job-conditions"])

HEADERS = ("職缺", "類型", "條件種類", "條件內容")
TYPES = ("必要", "加分")
KINDS = ("學歷", "技能關鍵字", "語言", "證照", "工作年資", "可配合排班", "自由文字")
MAX_ROWS = 2000
MAX_BYTES = 2 * 1024 * 1024


def _parse_content(kind: str, raw: str) -> tuple[str | None, str | None, str | None, str | None]:
    """回傳 (operator, value, unit, error)。"""
    text = raw.strip()
    if kind == "學歷":
        value = re.sub(r"以上$", "", text).strip()
        return (">=", value, None, None) if value else (None, None, None, "學歷條件內容不可空白")
    if kind == "工作年資":
        m = re.match(r"^(\d+(?:\.\d+)?)\s*年?\s*(以上)?$", text)
        if not m:
            return None, None, None, "工作年資請填數字，例如「3 年以上」"
        return ">=", m.group(1), "年", None
    if kind == "期望薪資":
        m = re.match(r"^([\d,]+)\s*元?\s*(以下)?$", text)
        if not m:
            return None, None, None, "期望薪資請填月薪上限的數字，例如「50000 以下」"
        return "<=", m.group(1).replace(",", ""), "元（月薪）", None
    if kind == "自由文字":
        return None, text, None, None if text else "自由文字條件內容不可空白"
    # 技能關鍵字、語言、證照、可配合排班
    return "包含", text, None, None if text else f"{kind}條件內容不可空白"


def parse_rows(content: bytes) -> tuple[list[dict[str, Any]], list[str]]:
    """讀取 Excel，回傳列資料與檔案層級的錯誤。每列含 row（Excel 列號）、job_title、type、kind、raw 與錯誤。"""
    try:
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception:  # noqa: BLE001 - 任何無法開啟的檔案都回報同一訊息
        return [], ["無法讀取 Excel 檔案，請確認是 .xlsx 格式"]
    sheet = wb.active
    rows = list(sheet.iter_rows(values_only=True))
    wb.close()
    if not rows:
        return [], ["檔案是空的"]
    header = [str(c).strip() if c is not None else "" for c in rows[0]]
    missing = [h for h in HEADERS if h not in header]
    if missing:
        return [], [f"缺少欄位：{'、'.join(missing)}"]
    index = {h: header.index(h) for h in HEADERS}
    data = []
    for number, row in enumerate(rows[1:], start=2):
        if all(c is None or str(c).strip() == "" for c in row):
            continue
        data.append({
            "row": number,
            "job_title": _cell(row, index["職缺"]),
            "type": _cell(row, index["類型"]),
            "kind": _cell(row, index["條件種類"]),
            "raw": _cell(row, index["條件內容"]),
        })
    if len(data) > MAX_ROWS:
        return [], [f"列數超過上限 {MAX_ROWS} 列"]
    return data, []


def _cell(row: tuple, position: int) -> str:
    value = row[position] if position < len(row) else None
    return "" if value is None else str(value).strip()


def validate(conn: sqlite3.Connection, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """每列加上 job_id、operator、value、unit 與錯誤訊息（error 為 None 表示可匯入）。"""
    titles = {row["title"]: row["id"] for row in conn.execute("SELECT id, title FROM jobs")}
    out = []
    for item in rows:
        error = None
        job_id = titles.get(item["job_title"])
        operator = value = unit = None
        if not item["job_title"]:
            error = "職缺不可空白"
        elif job_id is None:
            error = f"找不到職缺「{item['job_title']}」"
        elif item["type"] not in TYPES:
            error = "類型只能是「必要」或「加分」"
        elif item["kind"] not in KINDS:
            error = f"條件種類不正確：{item['kind']}"
        else:
            operator, value, unit, error = _parse_content(item["kind"], item["raw"])
        out.append({**item, "job_id": job_id, "operator": operator, "value": value, "unit": unit, "error": error})
    return out


def _summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    by_job: dict[str, dict[str, int]] = {}
    for r in rows:
        if r["error"] is None:
            bucket = by_job.setdefault(r["job_title"], {"必要": 0, "加分": 0})
            bucket[r["type"]] += 1
    return {"valid": sum(1 for r in rows if r["error"] is None), "errors": sum(1 for r in rows if r["error"]), "by_job": by_job}


def store_conditions(conn: sqlite3.Connection, checked: list[dict[str, Any]], file_name: str,
                     uploaded_by: int | None) -> tuple[int, int]:
    """寫入一批條件（已通過驗證）：舊條件停用、新條件寫入，之後重新判定相關職缺的履歷。
    回傳 (批次 id, 重新判定的筆數)。不 commit，由呼叫端決定交易範圍。"""
    now = clock.now_str()
    cur = conn.execute(
        "INSERT INTO job_condition_batches (file_name, uploaded_by, uploaded_at, row_count) VALUES (?, ?, ?, ?)",
        (file_name, uploaded_by, now, len(checked)),
    )
    batch_id = cur.lastrowid
    job_ids = sorted({r["job_id"] for r in checked})
    for job_id in job_ids:
        conn.execute("UPDATE job_conditions SET is_active = 0 WHERE job_id = ? AND is_active = 1", (job_id,))
    for r in checked:
        conn.execute(
            "INSERT INTO job_conditions (job_id, type, kind, operator, value, unit, raw_text, import_batch_id, source_row)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (r["job_id"], r["type"], r["kind"], r["operator"], r["value"], r["unit"], r["raw"], batch_id, r["row"]),
        )
    from backend.features.resumes.matching import evaluate_job

    re_evaluated = sum(evaluate_job(conn, job_id) for job_id in job_ids)
    return batch_id, re_evaluated


@router.post("/import")
def import_conditions(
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
    checked = validate(conn, rows)
    result = {"dry_run": dry_run, "rows": checked, "summary": _summary(checked), "imported": False}
    if dry_run:
        return result
    if any(r["error"] for r in checked):
        raise ApiError(400, "VALIDATION_ERROR", "有錯誤列，整批未匯入；請修正後重新上傳")
    if not checked:
        raise ApiError(400, "EMPTY", "沒有可匯入的條件列")

    batch_id, re_evaluated = store_conditions(conn, checked, file.filename or "upload.xlsx", user.id)
    log_access(conn, "job_update", user_id=user.id, target_type="job", target_id=None,
               ip=request.client.host if request.client else None)
    conn.commit()
    result.update(imported=True, batch_id=batch_id, re_evaluated=re_evaluated)
    return result
