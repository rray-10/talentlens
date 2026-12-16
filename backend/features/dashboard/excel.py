"""週報 Excel（A11）：與畫面、PDF 共用同一份 report() 資料，範圍與篩選相同。

全部區塊放在同一個工作表「週報」，由上到下依序：
1. 標題與統計資訊  2. 摘要（四個數字與率）  3. 渠道招募成效  4. 職缺 × 渠道交叉分析（四種指標）
5. 各職缺招募漏斗  6. 各職缺比較  7. 結案數（依原因）  8. 各狀態人數
率的儲存格為數值（百分比格式），分母為零顯示「—」。
"""

from __future__ import annotations

from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.worksheet import Worksheet

from .pdf import CROSS_METRICS, SOURCE_ORDER, STAGES, _cross_matrix

HEAD_FILL = PatternFill("solid", fgColor="ECEFF6")
BOLD = Font(bold=True)
TITLE = Font(bold=True, size=14)
PCT = "0.0%"


def _rate_cell(ws: Worksheet, row: int, col: int, value: float | None) -> None:
    cell = ws.cell(row=row, column=col)
    if value is None:
        cell.value = "—"
        cell.alignment = Alignment(horizontal="right")
    else:
        cell.value = value
        cell.number_format = PCT


def _header(ws: Worksheet, row: int, labels: list[str]) -> None:
    for col, label in enumerate(labels, start=1):
        cell = ws.cell(row=row, column=col, value=label)
        cell.font = BOLD
        cell.fill = HEAD_FILL


def _section(ws: Worksheet, row: int, title: str, note: str | None = None) -> int:
    ws.cell(row=row, column=1, value=title).font = Font(bold=True, size=12)
    if note:
        ws.cell(row=row, column=2, value=note).font = Font(color="475569")
    return row + 1


def _stat_row(ws: Worksheet, row: int, values: list[object], rates: dict[str, float | None] | None = None) -> None:
    for col, v in enumerate(values, start=1):
        ws.cell(row=row, column=col, value=v)
    if rates is not None:
        for col, key in enumerate(("matched", "interview", "hired"), start=len(values) + 1):
            _rate_cell(ws, row, col, rates[key])


def build_report_xlsx(report: dict, *, exporter: str, job_label: str, per_job: bool) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "週報"
    total = report["funnel"]["total"]
    total_rates = report["funnel"]["total"]["rates"]
    period = report["period"]
    prev = report["previous_period"]

    row = 1
    ws.cell(row=row, column=1, value="招募統計週報").font = TITLE
    row += 1
    lines = [
        f"統計區間：{period['start']} ～ {period['end']}（依收件期間篩選，成果追蹤至目前）",
        f"對比期間：{prev['start']} ～ {prev['end']}" if prev else "未設定對比期間",
        f"職缺：{job_label}",
        f"匯出人：{exporter}",
        f"資料時間：{report['generated_at']}",
    ]
    for line in lines:
        ws.cell(row=row, column=1, value=line)
        row += 1

    # 2. 摘要
    row += 1
    row = _section(ws, row, "摘要")
    _header(ws, row, ["項目", "數量", "符合率", "邀約成功率", "錄取率"])
    row += 1
    ws.cell(row=row, column=1, value="收到履歷")
    ws.cell(row=row, column=2, value=total["received"])
    row += 1
    ws.cell(row=row, column=1, value="符合")
    ws.cell(row=row, column=2, value=total["matched"])
    _rate_cell(ws, row, 3, total_rates["matched"])
    row += 1
    ws.cell(row=row, column=1, value="已安排面試")
    ws.cell(row=row, column=2, value=total["interview"])
    _rate_cell(ws, row, 4, total_rates["interview"])
    row += 1
    ws.cell(row=row, column=1, value="已錄取")
    ws.cell(row=row, column=2, value=total["hired"])
    _rate_cell(ws, row, 5, total_rates["hired"])
    row += 2

    # 3. 渠道招募成效（依符合率由高到低，與畫面預設排序相同）
    sources = report["sources"]
    row = _section(ws, row, "渠道招募成效", "符合率 = 符合 ÷ 收到履歷；邀約成功率 = 已安排面試 ÷ 符合；錄取率 = 已錄取 ÷ 已安排面試。")
    _header(ws, row, ["渠道", "收到", "符合", "已安排面試", "已錄取", "符合率", "邀約成功率", "錄取率"])
    row += 1
    for r in sorted(sources["by_source"], key=lambda r: -(r["rates"]["matched"] or -1)):
        _stat_row(ws, row, [r["source"], r["received"], r["matched"], r["interview"], r["hired"]], r["rates"])
        row += 1
    t = sources["total"]
    _stat_row(ws, row, ["總計", t["received"], t["matched"], t["interview"], t["hired"]], t["rates"])
    for col in range(1, 9):
        ws.cell(row=row, column=col).font = BOLD
    row += 2

    # 4. 職缺 × 渠道交叉分析（四種指標；未選職缺時只有渠道總計）
    cells = report["cross"]["cells"]
    sources_order = [s for s in SOURCE_ORDER if any(c["source"] == s for c in cells)]
    sources_order += sorted({c["source"] for c in cells} - set(sources_order))
    row = _section(ws, row, "職缺 × 渠道交叉分析", "履歷量為收到履歷數；其餘為率，分母為零顯示「—」。")
    for metric_label, metric_key in CROSS_METRICS:
        ws.cell(row=row, column=1, value=metric_label).font = BOLD
        row += 1
        header, matrix_rows = _cross_matrix(cells, sources_order, metric_key, per_job)
        _header(ws, row, header)
        row += 1
        for line in matrix_rows:
            ws.cell(row=row, column=1, value=line[0])
            for col, text in enumerate(line[1:], start=2):
                if text == "—" or metric_key is None:
                    ws.cell(row=row, column=col, value=text)
                else:
                    ws.cell(row=row, column=col, value=float(text.rstrip("%")) / 100)
                    ws.cell(row=row, column=col).number_format = PCT
            row += 1
        ws.cell(row=row, column=1, value="渠道總計").font = BOLD
        for col, s in enumerate(sources_order, start=2):
            row_src = next((r for r in sources["by_source"] if r["source"] == s), None)
            if row_src is None:
                ws.cell(row=row, column=col, value="—")
            elif metric_key is None:
                ws.cell(row=row, column=col, value=row_src["received"])
            else:
                _rate_cell(ws, row, col, row_src["rates"][metric_key])
        row += 2

    # 5. 各職缺招募漏斗（累計人數；百分比以收到履歷為分母）
    row = _section(ws, row, "各職缺招募漏斗", "累計人數：曾到達該階段的人數（含之後又前進的）。百分比以收到履歷為分母。")
    funnel_rows = [("全部職缺總計", total)] if not per_job else [(r["title"], r) for r in report["funnel"]["by_job"]]
    for title, counts in funnel_rows:
        ws.cell(row=row, column=1, value=title).font = BOLD
        row += 1
        _header(ws, row, ["階段", "人數", "占收到履歷"])
        row += 1
        received = counts["received"]
        for label, key in STAGES:
            ws.cell(row=row, column=1, value=label)
            ws.cell(row=row, column=2, value=counts[key])
            _rate_cell(ws, row, 3, None if (counts[key] == 0 and received == 0) else counts[key] / max(1, received))
            row += 1
        row += 1

    # 6. 各職缺比較
    row = _section(ws, row, "各職缺比較")
    _header(ws, row, ["職缺", "收到", "符合", "已安排面試", "已錄取", "符合率", "邀約成功率", "錄取率"])
    row += 1
    for r in report["funnel"]["by_job"] + [{"title": "總計", **total}]:
        _stat_row(ws, row, [r["title"], r["received"], r["matched"], r["interview"], r["hired"]], r["rates"])
        row += 1
    row += 1

    # 7. 結案數（依原因，固定八項）
    row = _section(ws, row, "結案數", "（依原因）")
    _header(ws, row, ["結案原因", "筆數"])
    row += 1
    for r in report["close_reasons"]:
        ws.cell(row=row, column=1, value=r["label"])
        ws.cell(row=row, column=2, value=r["count"])
        row += 1
    ws.cell(row=row, column=1, value="總計").font = BOLD
    ws.cell(row=row, column=2, value=sum(r["count"] for r in report["close_reasons"])).font = BOLD
    row += 2

    # 8. 各狀態人數（目前狀態）
    row = _section(ws, row, "各狀態人數", f"（目前狀態，截至 {report['generated_at']}）")
    _header(ws, row, ["目前狀態", "人數"])
    row += 1
    for r in report["status_counts"]:
        ws.cell(row=row, column=1, value=r["label"])
        ws.cell(row=row, column=2, value=r["count"])
        row += 1

    ws.column_dimensions["A"].width = 22
    for col in "BCDEFGH":
        ws.column_dimensions[col].width = 14

    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
