# 履歷列表匯出 Excel（P03「匯出 Excel」）
#
# - 欄位與列表相同；不含 Email、電話與任何敏感欄位（CLAUDE.md 硬性規則 5）。檔案離開系統後無法控管，只放篩選需要的資訊。
# - 文字開頭為 = + - @ 等字元時一律存成文字，避免履歷內容在 Excel 中被當成公式執行（CSV／公式注入）。
from __future__ import annotations

from io import BytesIO

from openpyxl import Workbook
from openpyxl.cell.cell import Cell

XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

# 一次最多匯出的筆數；超過請縮小篩選範圍
MAX_EXPORT_ROWS = 5000

# (表頭, 欄寬, 取值)
_COLUMNS: list[tuple[str, int, str]] = [
    ("收信時間", 18, "received_at"),
    ("姓名", 12, "name"),
    ("應徵職缺", 22, "job_title"),
    ("來源", 12, "source"),
    ("學校", 20, "school"),
    ("科系", 18, "major"),
    ("學歷", 8, "degree"),
    ("年資", 12, "experience_range"),
    ("投遞類型", 10, "origin"),
    ("配對結果", 10, "match_result"),
    ("條件摘要", 36, "condition_summary"),
    ("流程階段", 12, "stage"),
    ("結案時間", 18, "closed_at"),
    ("結案原因", 14, "close_reason"),
    ("負責人", 10, "recruiter"),
]

HEADERS = [header for header, _, _ in _COLUMNS]

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _display_time(iso: object) -> object:
    """API 的 ISO 時間（2026-12-01T09:00:00+08:00）→ 台北時間「2026-12-01 09:00」。"""
    if isinstance(iso, str) and "T" in iso:
        return iso[:16].replace("T", " ")
    return iso


def _set_text_safe(cell: Cell, value: object) -> None:
    cell.value = value
    if isinstance(value, str) and value.startswith(_FORMULA_PREFIXES):
        # 強制為文字儲存格，Excel 不會當成公式計算
        cell.data_type = "s"
        cell.quotePrefix = True


def build_workbook(items: list[dict[str, object]]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "履歷"
    ws.append(HEADERS)
    for index, (_, width, _) in enumerate(_COLUMNS, start=1):
        ws.column_dimensions[ws.cell(row=1, column=index).column_letter].width = width
    ws.freeze_panes = "A2"

    for row_index, item in enumerate(items, start=2):
        for col_index, (_, _, key) in enumerate(_COLUMNS, start=1):
            value = item.get(key)
            if key in ("received_at", "closed_at"):
                value = _display_time(value)
            _set_text_safe(ws.cell(row=row_index, column=col_index), value)

    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
