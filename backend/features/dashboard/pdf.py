"""週報 PDF（US-15）。版面對齊首頁「週報統計」畫面，資料來自同一份 report()，不另外計算。

畫面對應（由上到下）：
1. 標題與統計資訊（區間、上一期、職缺、匯出人、資料時間）
2. 四張摘要卡（收到履歷、成功轉寄主管、面試中、已錄取；含上一期與差額）
3. 漏斗（全部職缺總計；多選職缺時每個職缺各一張）
4. 各職缺比較（含轉換率說明）
5. 封存數（依原因）、各狀態人數（截至資料時間，目前狀態）

字型：backend/assets/fonts/NotoSansTC-Regular-subset.ttf（Noto Sans TC，SIL OFL，見同目錄授權檔）。
"""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

from reportlab.graphics.shapes import Drawing, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

FONT_NAME = "NotoSansTC"
FONT_PATH = Path(__file__).resolve().parents[2] / "assets" / "fonts" / "NotoSansTC-Regular-subset.ttf"

# 顏色與前端 theme.ts（亮色）一致
SURFACE = colors.HexColor("#FFFFFF")
CHART_LINE = colors.HexColor("#0F3B8C")
LINE = colors.HexColor("#CBD5E1")
HEAD = colors.HexColor("#ECEFF6")
TEXT = colors.HexColor("#0F172A")
MUTED = colors.HexColor("#475569")
# 漏斗由淺到深，與畫面 FunnelChart 的 SHADES 相同
FUNNEL_SHADES = [0.35, 0.55, 0.78, 1.0]
STAGES = [("收到履歷", "received"), ("成功轉寄主管", "forwarded"), ("面試中", "interview"), ("已錄取", "hired")]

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


def _mix(shade: float) -> colors.Color:
    """與白底混色，等同畫面 color-mix(in srgb, 主色 shade%, 底色)。"""
    return colors.Color(
        SURFACE.red * (1 - shade) + CHART_LINE.red * shade,
        SURFACE.green * (1 - shade) + CHART_LINE.green * shade,
        SURFACE.blue * (1 - shade) + CHART_LINE.blue * shade,
    )


def _funnel_drawing(counts: dict, width: float) -> Drawing:
    """置中漏斗：左側階段與人數、中間依人數等比例的橫條（與畫面 FunnelChart 相同規則）。"""
    received = counts["received"]
    base = max(1, received)
    row_h = 13 * mm
    label_w = 52 * mm
    bar_area = width - label_w - 8 * mm
    height = row_h * len(STAGES)
    d = Drawing(width, height)
    for i, (label, key) in enumerate(STAGES):
        value = counts[key]
        top = height - i * row_h
        y_mid = top - row_h / 2
        pct = None if (value == 0 and received == 0) else value / base
        d.add(String(label_w - 2 * mm, y_mid + 2, label, fontName=FONT_NAME, fontSize=9, fillColor=TEXT, textAnchor="end"))
        d.add(String(
            label_w - 2 * mm, y_mid - 9, f"{value} 筆（{_rate(pct)}）",
            fontName=FONT_NAME, fontSize=9, fillColor=MUTED, textAnchor="end",
        ))
        bar_w = bar_area * (value / base)
        if value > 0:
            bar_w = max(bar_w, 2 * mm)
        x = label_w + 4 * mm + (bar_area - bar_w) / 2
        if bar_w > 0:
            d.add(Rect(x, y_mid - 3.5 * mm, bar_w, 7 * mm, rx=1.5, ry=1.5, fillColor=_mix(FUNNEL_SHADES[i]), strokeColor=None))
    return d


def render_report_pdf(report: dict, *, exporter: str, job_label: str, per_job: bool) -> bytes:
    _ensure_font()
    title = ParagraphStyle("title", fontName=FONT_NAME, fontSize=18, leading=24, textColor=TEXT)
    h2 = ParagraphStyle("h2", fontName=FONT_NAME, fontSize=12, leading=18, textColor=TEXT, spaceBefore=12, spaceAfter=6)
    body = ParagraphStyle("body", fontName=FONT_NAME, fontSize=9, leading=13, textColor=MUTED)
    card_label = ParagraphStyle("card_label", fontName=FONT_NAME, fontSize=9, leading=13, textColor=MUTED)
    card_value = ParagraphStyle("card_value", fontName=FONT_NAME, fontSize=20, leading=26, textColor=TEXT)
    card_prev = ParagraphStyle("card_prev", fontName=FONT_NAME, fontSize=9, leading=13, textColor=MUTED)

    period = report["period"]
    prev = report["previous_period"]
    total = report["funnel"]["total"]
    prev_total = report["previous_funnel"]["total"]
    generated = report["generated_at"]
    page_width = A4[0] - 36 * mm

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
        Paragraph(f"統計區間：{period['start']} ～ {period['end']}", body),
        Paragraph(f"與上一期比較：{prev['start']} ～ {prev['end']}", body),
        Paragraph(f"職缺：{job_label}", body),
        Paragraph(f"匯出人：{exporter}", body),
        Paragraph(f"資料時間：{generated}（各狀態人數為此時的目前狀態）", body),
    ]

    # 1) 四張摘要卡：與畫面相同的四個階段與「上一期 N（±差額）」
    cards = []
    for label, key in STAGES:
        cur = total[key]
        prv = prev_total[key]
        cards.append([
            Paragraph(label, card_label),
            Paragraph(str(cur), card_value),
            Paragraph(f"上一期 {prv}（{_diff(cur, prv)}）", card_prev),
        ])
    card_table = Table([cards], colWidths=[page_width / 4] * 4)
    card_table.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.6, LINE),
        ("INNERGRID", (0, 0), (-1, -1), 0.6, LINE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
    ]))
    story += [Paragraph("摘要", h2), card_table]

    # 2) 漏斗：未選職缺時為總計一張；多選時每個職缺一張（與畫面相同）
    by_job = report["funnel"]["by_job"]
    story.append(Paragraph("漏斗", h2))
    story.append(Paragraph(
        "累計人數：同一批在期間內收到的履歷，曾到達該階段的人數（含之後又前進的）。百分比以收到履歷為分母。",
        body,
    ))
    story.append(Spacer(1, 6))
    if not per_job:
        story.append(KeepTogether([Paragraph("全部職缺總計", card_value.clone("funnel_title", fontSize=10, leading=14)), _funnel_drawing(total, page_width)]))
    else:
        for row in by_job:
            story.append(KeepTogether([Paragraph(row["title"], card_value.clone("funnel_title2", fontSize=10, leading=14)), _funnel_drawing(row, page_width)]))
            story.append(Spacer(1, 6))

    # 3) 各職缺比較（與畫面表格相同欄位；率的分母見畫面說明）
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
    story += [
        Paragraph("各職缺比較", h2),
        Paragraph("轉寄率 = 成功轉寄 ÷ 收到履歷；面試率 = 面試中 ÷ 成功轉寄；錄用率 = 已錄取 ÷ 面試中。", body),
        Spacer(1, 4),
        table(rows, [46 * mm] + [18 * mm] * 7),
    ]

    # 4) 封存數與各狀態人數
    reasons = report["archive_reasons"] or [{"label": "（期間內沒有資料）", "count": ""}]
    story.append(KeepTogether([
        Paragraph("封存數（依原因）", h2),
        table([["封存原因", "筆數"]] + [[r["label"], str(r["count"])] for r in reasons], [90 * mm, 30 * mm]),
    ]))

    status_rows = [["狀態", "人數"]] + [[r["label"], str(r["count"])] for r in report["status_counts"]]
    story.append(KeepTogether([
        Paragraph(f"各狀態人數（截至 {generated}，目前狀態）", h2),
        table(status_rows, [90 * mm, 30 * mm]),
    ]))

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
        title="招募統計週報", author=exporter,
    )
    doc.build(story)
    return buffer.getvalue()
