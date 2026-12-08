"""週報 PDF（US-15）。使用與畫面相同的 report() 資料，不另外計算。

字型：backend/assets/fonts/NotoSansTC-Regular-subset.ttf（Noto Sans TC，SIL OFL，見同目錄授權檔）。
"""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

FONT_NAME = "NotoSansTC"
FONT_PATH = Path(__file__).resolve().parents[2] / "assets" / "fonts" / "NotoSansTC-Regular-subset.ttf"
LINE = colors.HexColor("#CBD5E1")
HEAD = colors.HexColor("#ECEFF6")
TEXT = colors.HexColor("#0F172A")
MUTED = colors.HexColor("#475569")

_registered = False


def _ensure_font() -> None:
    global _registered
    if not _registered:
        pdfmetrics.registerFont(TTFont(FONT_NAME, str(FONT_PATH)))
        _registered = True


def _rate(value) -> str:
    return "—" if value is None else f"{value * 100:.1f}%"


def _diff(current: int, previous: int) -> str:
    d = current - previous
    return "±0" if d == 0 else (f"+{d}" if d > 0 else f"{d}")


def render_report_pdf(report: dict, *, exporter: str, job_label: str) -> bytes:
    _ensure_font()
    title = ParagraphStyle("title", fontName=FONT_NAME, fontSize=18, leading=24, textColor=TEXT)
    h2 = ParagraphStyle("h2", fontName=FONT_NAME, fontSize=12, leading=18, textColor=TEXT, spaceBefore=10, spaceAfter=4)
    body = ParagraphStyle("body", fontName=FONT_NAME, fontSize=9, leading=13, textColor=MUTED)

    period = report["period"]
    prev = report["previous_period"]
    total = report["funnel"]["total"]
    prev_total = report["previous_funnel"]["total"]
    generated = report["generated_at"]

    def table(rows, widths, align_right_from=1):
        t = Table(rows, colWidths=widths, repeatRows=1)
        style = [
            ("FONTNAME", (0, 0), (-1, -1), FONT_NAME),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("TEXTCOLOR", (0, 0), (-1, -1), TEXT),
            ("BACKGROUND", (0, 0), (-1, 0), HEAD),
            ("GRID", (0, 0), (-1, -1), 0.4, LINE),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]
        if align_right_from is not None:
            style.append(("ALIGN", (align_right_from, 0), (-1, -1), "RIGHT"))
        t.setStyle(TableStyle(style))
        return t

    story = [
        Paragraph("招募統計週報", title),
        Spacer(1, 4),
        Paragraph(f"統計區間：{period['start']} ～ {period['end']}（上一期：{prev['start']} ～ {prev['end']}）", body),
        Paragraph(f"職缺：{job_label}", body),
        Paragraph(f"匯出人：{exporter}", body),
        Paragraph(f"匯出時間：{generated}（資料時間：截至 {generated}；各狀態人數為目前狀態）", body),
    ]

    # 摘要與漏斗四階段一致
    stages = [
        ("收到履歷", "received", None),
        ("成功轉寄主管", "forwarded", "forwarded"),
        ("面試中", "interview", "interview"),
        ("已錄取", "hired", "hired"),
    ]
    rows = [["階段", "人數", "占收到履歷", "上一期", "差額"]]
    for label, key, _ in stages:
        cur = total[key]
        rows.append([
            label,
            str(cur),
            _rate(cur / total["received"]) if total["received"] else "—",
            str(prev_total[key]),
            _diff(cur, prev_total[key]),
        ])
    story += [Paragraph("摘要與漏斗", h2), table(rows, [42 * mm, 26 * mm, 40 * mm, 26 * mm, 26 * mm])]

    # 各職缺比較（只有一個職缺時仍列出）
    by_job = report["funnel"]["by_job"]
    rows = [["職缺", "收到", "成功轉寄", "面試中", "已錄取", "轉寄率", "面試率", "錄用率"]]
    for row in by_job:
        rows.append([
            row["title"], str(row["received"]), str(row["forwarded"]), str(row["interview"]), str(row["hired"]),
            _rate(row["rates"]["forwarded"]), _rate(row["rates"]["interview"]), _rate(row["rates"]["hired"]),
        ])
    rows.append([
        "總計", str(total["received"]), str(total["forwarded"]), str(total["interview"]), str(total["hired"]),
        _rate(total["rates"]["forwarded"]), _rate(total["rates"]["interview"]), _rate(total["rates"]["hired"]),
    ])
    story += [Paragraph("各職缺比較", h2), table(rows, [46 * mm] + [18 * mm] * 7)]

    # 封存數與各狀態人數
    reasons = report["archive_reasons"] or [{"label": "（期間內沒有資料）", "count": ""}]
    story += [Paragraph("封存數（依原因）", h2), table([["封存原因", "筆數"]] + [[r["label"], str(r["count"])] for r in reasons], [90 * mm, 30 * mm])]

    status_rows = [["狀態", "人數"]] + [[r["label"], str(r["count"])] for r in report["status_counts"]]
    story += [
        Paragraph(f"各狀態人數（截至 {generated}，目前狀態）", h2),
        table(status_rows, [90 * mm, 30 * mm]),
    ]

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
        title="招募統計週報", author=exporter,
    )
    doc.build(story)
    return buffer.getvalue()
