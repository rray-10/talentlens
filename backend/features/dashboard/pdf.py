"""週報 PDF（US-15）。版面對齊首頁「週報統計」畫面，資料來自同一份 report()，不另外計算。

畫面對應（由上到下）：
1. 標題與統計資訊（區間、對比期間、職缺、匯出人、資料時間）
2. 四張摘要卡（收到履歷、符合、面試、已錄取；率與對比期間，對比關閉時不顯示）
3. 渠道招募成效（渠道表，依符合率由高到低）
4. 職缺 × 渠道交叉矩陣（預設顯示符合率；含渠道總計列）
5. 各職缺招募漏斗（全部職缺總計；多選職缺時每個職缺各一張）
6. 各職缺比較
7. 結案數（依原因，8 項）、各狀態人數（目前狀態，截至資料時間）

字型：backend/assets/fonts/NotoSansTC-Regular-subset.ttf（Noto Sans TC，SIL OFL，見同目錄授權檔）。
"""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

from reportlab.graphics.charts.piecharts import Pie
from reportlab.graphics.shapes import Circle, Drawing, Rect, String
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
STAGES = [("收到履歷", "received"), ("符合", "matched"), ("已安排面試", "interview"), ("已錄取", "hired")]
SOURCE_ORDER = ["104", "111", "小雞上工", "內推", "自行投遞", "其他（待確認）"]
SOURCE_COLORS = {
    "104": "#0F3B8C",
    "111": "#0E7C6B",
    "小雞上工": "#B45309",
    "內推": "#7C3AED",
    "自行投遞": "#DB2777",
    "其他（待確認）": "#475569",
}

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


def _sorted_sources(rows: list[dict]) -> list[dict]:
    """渠道依 SOURCE_ORDER 排序，未列出的來源排在後面；畫面表格預設依符合率由高到低。"""
    return sorted(rows, key=lambda r: (SOURCE_ORDER.index(r["source"]) if r["source"] in SOURCE_ORDER else len(SOURCE_ORDER)))


CROSS_METRICS = [("履歷量", None), ("符合率", "matched"), ("邀約成功率", "interview"), ("錄取率", "hired")]


def _cross_matrix(cells: list[dict], sources: list[str], metric: str | None, show_jobs: bool) -> tuple[list[str], list[list[str]]]:
    """交叉矩陣：列為職缺（僅選了職缺時列出）、欄為渠道；metric=None 為收到履歷數，其餘為率。"""
    jobs: dict[object, str] = {}
    if show_jobs:
        for c in cells:
            jobs.setdefault(c["job_id"], c["title"])
    by_key = {(c["job_id"], c["source"]): c for c in cells}

    def value(c: dict | None) -> str:
        if c is None:
            return "—"
        if metric is None:
            return str(c["received"]) if c["received"] else "—"
        return _rate(c["rates"][metric])

    rows = []
    for job_id, title in sorted(jobs.items(), key=lambda kv: str(kv[1])):
        rows.append([title] + [value(by_key.get((job_id, src))) for src in sources])
    return ["職缺"] + sources, rows


def _donut(sources: list[dict], total_received: int, width: float) -> Drawing:
    """渠道圓環圖（與畫面相同：依來源順序，中間為總數）；下方列出各渠道的筆數與百分比。"""
    size = 46 * mm
    d = Drawing(width, size + 6 * mm + len(sources) * 5 * mm)
    cx, cy = size / 2 + 4 * mm, size / 2 + 4 * mm + len(sources) * 5 * mm
    ordered = sorted(sources, key=lambda r: (SOURCE_ORDER.index(r["source"]) if r["source"] in SOURCE_ORDER else len(SOURCE_ORDER)))
    total = sum(r["received"] for r in ordered)
    if total == 0:
        d.add(String(0, cy, "期間內沒有履歷", fontName=FONT_NAME, fontSize=9, fillColor=MUTED))
        return d
    pie = Pie()
    pie.x, pie.y = cx - size / 2, cy - size / 2
    pie.width = pie.height = size
    pie.data = [r["received"] for r in ordered if r["received"] > 0]
    pie.labels = None
    pie.startAngle = 90
    pie.direction = "clockwise"
    shown = [r for r in ordered if r["received"] > 0]
    for i, r in enumerate(shown):
        pie.slices[i].fillColor = colors.HexColor(SOURCE_COLORS.get(r["source"], "#64748B"))
        pie.slices[i].strokeWidth = 0
    d.add(pie)
    d.add(Circle(cx, cy, size * 0.3, fillColor=colors.white, strokeColor=None))
    d.add(String(cx, cy + 2, str(total_received), fontName=FONT_NAME, fontSize=14, fillColor=TEXT, textAnchor="middle"))
    d.add(String(cx, cy - 9, "收到履歷", fontName=FONT_NAME, fontSize=7, fillColor=MUTED, textAnchor="middle"))
    y = 4 * mm + (len(ordered) - 1) * 5 * mm
    for r in ordered:
        d.add(Rect(2 * mm, y, 3 * mm, 3 * mm, fillColor=colors.HexColor(SOURCE_COLORS.get(r["source"], "#64748B")), strokeColor=None))
        d.add(String(7 * mm, y + 0.5 * mm, r["source"], fontName=FONT_NAME, fontSize=8, fillColor=TEXT))
        pct = r["received"] / total
        d.add(String(width - 2 * mm, y + 0.5 * mm, f"{r['received']} 筆　{_rate(pct)}", fontName=FONT_NAME, fontSize=8, fillColor=MUTED, textAnchor="end"))
        y -= 5 * mm
    return d


def render_report_pdf(report: dict, *, exporter: str, job_label: str, per_job: bool) -> bytes:
    _ensure_font()
    title = ParagraphStyle("title", fontName=FONT_NAME, fontSize=18, leading=24, textColor=TEXT)
    h2 = ParagraphStyle("h2", fontName=FONT_NAME, fontSize=12, leading=18, textColor=TEXT, spaceBefore=12, spaceAfter=6)
    body = ParagraphStyle("body", fontName=FONT_NAME, fontSize=9, leading=13, textColor=MUTED)
    card_label = ParagraphStyle("card_label", fontName=FONT_NAME, fontSize=9, leading=13, textColor=MUTED)
    card_value = ParagraphStyle("card_value", fontName=FONT_NAME, fontSize=20, leading=26, textColor=TEXT)
    card_sub = ParagraphStyle("card_sub", fontName=FONT_NAME, fontSize=9, leading=13, textColor=MUTED)

    period = report["period"]
    prev = report["previous_period"]
    total = report["funnel"]["total"]
    prev_total = report["previous_funnel"]["total"] if report["previous_funnel"] else None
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

    compare_text = f"對比期間：{prev['start']} ～ {prev['end']}" if prev else "未設定對比期間"
    story = [
        Paragraph("招募統計週報", title),
        Spacer(1, 4),
        Paragraph(f"統計區間：{period['start']} ～ {period['end']}（依收件期間篩選，成果追蹤至目前）", body),
        Paragraph(compare_text, body),
        Paragraph(f"職缺：{job_label}", body),
        Paragraph(f"匯出人：{exporter}", body),
        Paragraph(f"資料時間：{generated}", body),
    ]

    # 2) 四張摘要卡：數字大、率小；有對比期間時加上對比與差額
    rate_cards = {"matched": ("符合率", "matched"), "interview": ("邀約成功率", "interview"), "hired": ("錄取率", "hired")}
    cards = []
    for label, key in STAGES:
        cells = [Paragraph(label, card_label), Paragraph(str(total[key]), card_value)]
        if key in rate_cards:
            name, rk = rate_cards[key]
            cells.append(Paragraph(f"{name} {_rate(total['rates'][rk])}", card_sub))
        if prev_total is not None:
            cells.append(Paragraph(f"對比 {prev_total[key]}（{_diff(total[key], prev_total[key])}）", card_sub))
        cards.append(cells)
    # 欄位：各卡高度不同，以 Table 單列橫排，每欄是一個子 Table
    card_parts = []
    for cells in cards:
        inner = Table([[c] for c in cells], colWidths=[page_width / 4 - 20])
        inner.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 1), ("BOTTOMPADDING", (0, 0), (-1, -1), 1)]))
        card_parts.append(inner)
    card_table = Table([card_parts], colWidths=[page_width / 4] * 4)
    card_table.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.6, LINE),
        ("INNERGRID", (0, 0), (-1, -1), 0.6, LINE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
    ]))
    story += [Paragraph("摘要", h2), card_table]

    # 3) 渠道招募成效：依符合率由高到低（畫面預設排序），列出分子／分母以外的率
    sources = report["sources"]
    ch_rows = [["渠道", "收到", "符合", "已安排面試", "已錄取", "符合率", "邀約成功率", "錄取率"]]
    ranked = sorted(sources["by_source"], key=lambda r: -(r["rates"]["matched"] or -1))
    for r in ranked:
        ch_rows.append([r["source"], str(r["received"]), str(r["matched"]), str(r["interview"]), str(r["hired"]),
                        _rate(r["rates"]["matched"]), _rate(r["rates"]["interview"]), _rate(r["rates"]["hired"])])
    t = sources["total"]
    ch_rows.append(["總計", str(t["received"]), str(t["matched"]), str(t["interview"]), str(t["hired"]),
                    _rate(t["rates"]["matched"]), _rate(t["rates"]["interview"]), _rate(t["rates"]["hired"])])
    story += [
        Paragraph("渠道招募成效", h2),
        Paragraph("符合率 = 符合 ÷ 收到履歷；邀約成功率 = 已安排面試 ÷ 符合；錄取率 = 已錄取 ÷ 已安排面試。", body),
        Spacer(1, 4),
        _donut(sources["by_source"], t["received"], 60 * mm),
        Spacer(1, 6),
        table(ch_rows, [40 * mm] + [18 * mm] * 7),
    ]

    # 4) 職缺 × 渠道交叉分析：四種指標（與畫面切換相同）；未選職缺時只顯示渠道總計
    sources_order = [s for s in SOURCE_ORDER if any(c["source"] == s for c in report["cross"]["cells"])]
    sources_order += sorted({c["source"] for c in report["cross"]["cells"]} - set(sources_order))
    story.append(Paragraph("職缺 × 渠道交叉分析", h2))
    story.append(Paragraph(
        "履歷量為收到履歷數；其餘為率，分母為零時顯示「—」。" + ("" if per_job else "未選職缺，僅顯示渠道總計。"),
        body,
    ))
    for metric_label, metric_key in CROSS_METRICS:
        header, matrix_rows = _cross_matrix(report["cross"]["cells"], sources_order, metric_key, per_job)
        total_row = [f"渠道總計"] + [
            (str(next((r["received"] for r in sources["by_source"] if r["source"] == s), 0)) if metric_key is None
             else _rate(next((r["rates"][metric_key] for r in sources["by_source"] if r["source"] == s), None)))
            for s in sources_order
        ]
        story += [
            Spacer(1, 4),
            Paragraph(metric_label, body),
            table([header] + matrix_rows + [total_row], [46 * mm] + [max(18, min(28, (page_width / mm - 46) / max(1, len(sources_order)))) * mm] * len(sources_order)),
        ]

    # 5) 各職缺招募漏斗：未選職缺時為總計一張；多選時每個職缺一張
    by_job = report["funnel"]["by_job"]
    story.append(Paragraph("各職缺招募漏斗", h2))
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

    # 6) 各職缺比較
    rows = [["職缺", "收到", "符合", "已安排面試", "已錄取", "符合率", "邀約成功率", "錄取率"]]
    for row in by_job:
        rows.append([
            row["title"], str(row["received"]), str(row["matched"]), str(row["interview"]), str(row["hired"]),
            _rate(row["rates"]["matched"]), _rate(row["rates"]["interview"]), _rate(row["rates"]["hired"]),
        ])
    rows.append([
        "總計", str(total["received"]), str(total["matched"]), str(total["interview"]), str(total["hired"]),
        _rate(total["rates"]["matched"]), _rate(total["rates"]["interview"]), _rate(total["rates"]["hired"]),
    ])
    story += [
        Paragraph("各職缺比較", h2),
        table(rows, [46 * mm] + [18 * mm] * 7),
    ]

    # 7) 結案數（8 項，已排序）與各狀態人數
    reasons = report["close_reasons"]
    story.append(KeepTogether([
        Paragraph("結案數　<font size=9 color='#475569'>（依原因）</font>", h2),
        table([["結案原因", "筆數"]] + [[r["label"], str(r["count"])] for r in reasons]
              + [["總計", str(sum(r["count"] for r in reasons))]], [90 * mm, 30 * mm]),
    ]))

    status_rows = [["目前狀態", "人數"]] + [[r["label"], str(r["count"])] for r in report["status_counts"]]
    story.append(KeepTogether([
        Paragraph(f"各狀態人數　<font size=9 color='#475569'>（目前狀態，截至 {generated}）</font>", h2),
        table(status_rows, [90 * mm, 30 * mm]),
    ]))

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
        title="招募統計週報", author=exporter,
    )
    doc.build(story)
    return buffer.getvalue()
