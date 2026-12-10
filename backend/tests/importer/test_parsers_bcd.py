# B 人力銀行、C 打工平台、D 人才網的解析器。樣本為仿照各平台版型自行編寫的虛構內容。
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pytest

from backend.features.importer.eml import TAIPEI, read_eml
from backend.features.importer.parsers import bank_b, part_c, talent_d

RECEIVED = datetime(2026, 10, 2, 10, 0, tzinfo=TAIPEI)


def _kv(key: str, value: str) -> str:
    return (
        f"<tr><td style='color:#666;width:110px;padding:3px 8px;vertical-align:top'>{key}</td>"
        f"<td style='padding:3px 8px;'>{value}</td></tr>"
    )


def _full_row(text: str) -> str:
    return f"<tr><td colspan='2' style='padding:14px 8px 4px;font-weight:bold'>{text}</td></tr>"


B_HTML = (
    "<html><body><table>"
    + _kv("", "應徵時間：2026/10/01　最新動態：2026/10/01")
    + _kv("應徵職務：", "全職-行政專員｜台北,近捷運內湖站 (07-01)（臺北市內湖區）")
    + _kv("自我推薦：", "您好，想應徵行政專員。")
    + "</table><table><tr><td style=\"padding:8px\"><b style=\"font-size:18px\">李小華</b>　代碼 87654321<br>"
    "<a href='x'>完整履歷</a></td></tr></table><table>"
    + _kv("", "女性 | 27歲 | 待業中")
    + _kv("身高體重", "160 公分/50 公斤")
    + _kv("婚姻兵役", "未婚/免役")
    + _kv("聯絡方式", "平日白天")
    + _kv("聯絡電話", "02-2345-6789")
    + _kv("電子郵件", "<a href='mailto:Hua.Li@Example.com'>Hua.Li@Example.com</a>")
    + _kv("聯絡地址", "新北市")
    + _full_row("■ 教育程度")
    + _kv("", "▍測試大學 企業管理學系 學士（2021 畢）")
    + _full_row("■ 求職條件")
    + _kv("履歷屬性", "全職")
    + _kv("期望薪資", "月薪 36,000 元")
    + _kv("可上班日", "兩週內")
    + _kv("上班地點", "臺北市")
    + _kv("其他條件", "不便出差")
    + _full_row("■ 工作經驗")
    + _kv("累計年資", "3~4年工作經驗")
    + _full_row("▍甲貿易有限公司 行政助理（3年）　2022/01 ~ 2025/06")
    + _kv("工作性質", "全職")
    + _kv("產業規模", "批發業 （30~100人）")
    + _kv("工作內容", "文件收發")
    + _full_row("■ 語文能力")
    + _kv("英文", "聽/中等、說/略懂、讀/中等、寫/略懂")
    + _full_row("■ 電腦專長")
    + _kv("專長", "Excel、Word")
    + _full_row("■ 專業證照")
    + _kv("證照", "TQC 文書處理")
    + _full_row("■ 自　　傳")
    + _kv("", "（未填寫）")
    + "</table></body></html>"
)

C_HTML = (
    '<html><body><table><tr><td style="background:#d6bcfa">C打工平台</td>'
    '<td style="background:#d6bcfa;text-align:right;padding:10px 12px">2026/09/30 20:15</td></tr></table>'
    "<p>Hello，招募負責人</p>"
    "<p>陳小美 應徵您的職缺「『兼職-客服專員』客服平台諮詢專線｜台北,近捷運內湖站 (09-30)」。</p>"
    '<p><b style="font-size:18px">陳小美</b><br><br>2005/03/04 女<br><br>0911222333<br><br>'
    "xiaomei@example.com<br><br>高雄市</p>"
    "<p><b>自我介紹</b><br>我是大學生，可以晚上排班。</p>"
    "<p><b>固定可排班的星期與時段區間？</b><br>週一、週三 18:00-22:00</p>"
    "</body></html>"
)

D_HTML = (
    "<html><body><h3>應徵職位資訊</h3>"
    "<p>職缺名稱： 行政專員（Administrative Specialist｜Lulusan Asing &amp; Penduduk baru）</p>"
    '<p><b style="font-size:18px">阮小玉</b><br>NGUYEN NGOC<br>測試大學 企業管理學系 學士</p>'
    "<h4>基本資料</h4><p>國籍: 越南<br>身份別：僑外生<br>出生日期: 1999-01-02<br>駕照：<br>就業狀態：待業中</p>"
    "<h4>聯絡方式</h4><p>電話: +886 912 345 678<br>Email: Yu.Nguyen@example.com<br>聯絡時間：09:00 ~ 18:00</p>"
    "<h4>求職條件</h4><p>應徵類別: 行政類<br>職務類別: 正職<br>希望工作地: 臺北市 - 內湖區<br>可到職日: 隨時<br>希望待遇: 面議</p>"
    "<h4>學歷</h4><p>測試大學 企業管理學系 學士（2022 畢）</p>"
    "<h4>工作經驗</h4><p><b>Taiwan－乙實業 管理部 ：行政專員 (2023年)</b><br>文件收發、報表整理。</p>"
    "<h4>技能專長</h4><p>Excel、Word</p>"
    "<h4>語言能力</h4><p>中文－聽：中等 | 說：中等 | 讀：中等 | 寫：略懂<br>越南文－聽：精通 | 說：精通 | 讀：精通 | 寫：精通</p>"
    "<h4>自傳與備註</h4><p>我在臺灣念完大學。</p>"
    "</body></html>"
)


# ---------- B 人力銀行 ----------

def test_bank_b_fields() -> None:
    r = bank_b.to_resume(bank_b.extract_raw(B_HTML), RECEIVED)
    assert (r.source, r.name, r.platform_code) == ("B 人力銀行", "李小華", "87654321")
    assert (r.phone, r.email, r.residence) == ("0223456789", "hua.li@example.com", "新北市")
    assert r.applied_at == "2026-10-01 00:00:00"
    assert r.employment_status == "待業中"  # 從「女性 | 27歲 | 待業中」只取出就業狀態
    assert (r.school, r.degree, r.graduation_year) == ("測試大學", "學士", 2021)
    assert (r.expected_salary_amount, r.work_type, r.contact_time) == (36000, "全職", "平日白天")
    assert r.experience_min_years == 3
    exp = r.experiences[0]
    assert (exp.company, exp.title, exp.start_month, exp.end_month) == ("甲貿易有限公司", "行政助理", "2022-01", "2025-06")
    assert (exp.industry, exp.company_size) == ("批發業", "30~100人")
    assert r.skills == ["Excel", "Word"] and r.certificates == "TQC 文書處理"
    assert r.autobiography is None  # 「（未填寫）」


def test_bank_b_drops_sensitive() -> None:
    raw = bank_b.extract_raw(B_HTML)
    dumped = repr(bank_b.to_resume(raw, RECEIVED))
    for forbidden in ("女性", "27歲", "160 公分", "未婚", "免役"):
        assert forbidden not in dumped
    assert {"基本資料.身高體重", "基本資料.婚姻兵役", "基本資料._2"} <= bank_b.sensitive_paths(raw)
    assert "基本資料._1" not in bank_b.sensitive_paths(raw)  # 應徵時間那一列不是敏感資料
    assert "未對應" not in bank_b.unused_fields(raw).values()


# ---------- C 打工平台 ----------

def test_part_c_fields() -> None:
    r = part_c.to_resume(part_c.extract_raw(C_HTML), RECEIVED)
    assert (r.source, r.name, r.phone, r.email, r.residence) == (
        "C 打工平台", "陳小美", "0911222333", "xiaomei@example.com", "高雄市",
    )
    assert r.platform_title == "『兼職-客服專員』客服平台諮詢專線｜台北,近捷運內湖站 (09-30)"
    assert r.applied_at == "2026-09-30 20:15:00"
    assert r.work_type == "兼職"
    assert r.available_shifts == "週一、週三 18:00-22:00"
    assert "大學生" in (r.cover_letter or "")
    assert r.experience_min_years is None  # 沒有經歷資料 = 未知，不是 0


def test_part_c_drops_birthday_and_gender() -> None:
    raw = part_c.extract_raw(C_HTML)
    dumped = repr(part_c.to_resume(raw, RECEIVED))
    assert "2005/03/04" not in dumped and " 女" not in dumped
    assert part_c.unused_fields(raw) == {"基本資料._1": "生日與性別"}


# ---------- D 人才網 ----------

def test_talent_d_fields() -> None:
    r = talent_d.to_resume(talent_d.extract_raw(D_HTML), RECEIVED)
    assert (r.source, r.name, r.english_name) == ("D 人才網", "阮小玉", "NGUYEN NGOC")
    assert r.platform_title == "行政專員（Administrative Specialist｜Lulusan Asing & Penduduk baru）"
    assert (r.phone, r.email) == ("0912345678", "yu.nguyen@example.com")  # +886 轉成 0 開頭
    assert (r.work_type, r.desired_location, r.employment_status) == ("全職", "臺北市 - 內湖區", "待業中")
    assert (r.school, r.graduation_year) == ("測試大學", 2022)
    assert [lang.language for lang in r.languages] == ["中文", "越南文"]
    assert r.languages[0].writing == "略懂"
    exp = r.experiences[0]
    assert (exp.company, exp.title, exp.start_month) == ("乙實業 管理部", "行政專員", None)
    assert r.experience_range == "2023年"
    assert r.experience_min_years is None  # 只有年份，交給人工確認
    assert any("人工確認" in w for w in r.warnings)


def test_talent_d_multiple_experiences_and_pipe_education() -> None:
    html = D_HTML.replace(
        "<p><b>Taiwan－乙實業 管理部 ：行政專員 (2023年)</b><br>文件收發、報表整理。</p>",
        "<p><b>Taiwan－乙實業 ：行政專員 (2021年)</b><br>文件收發。</p>"
        "<p><b>Taiwan－丙科技 ：行政助理 (2023年)</b><br>報表整理。</p>",
    ).replace("測試大學 企業管理學系 學士（2022 畢）", "測試大學 企業管理學系｜大學｜2020年 畢業")
    r = talent_d.to_resume(talent_d.extract_raw(html), RECEIVED)
    assert [(e.company, e.title) for e in r.experiences] == [("乙實業", "行政專員"), ("丙科技", "行政助理")]
    assert (r.school, r.major, r.degree, r.graduation_year) == ("測試大學", "企業管理學系", "大學", 2020)


def test_talent_d_drops_nationality_and_birth() -> None:
    raw = talent_d.extract_raw(D_HTML)
    dumped = repr(talent_d.to_resume(raw, RECEIVED))
    for forbidden in ("越南", "僑外生", "1999-01-02"):
        # 「越南文」是語言能力，不是國籍
        assert forbidden not in dumped.replace("越南文", "")
    assert r_unused_ok(talent_d.unused_fields(raw))


def r_unused_ok(unused: dict[str, str]) -> bool:
    return "未對應" not in unused.values() and {"基本資料.國籍", "基本資料.出生日期", "基本資料.身份別"} <= set(unused)


# ---------- 真實信件（只在本機有資料時執行） ----------

REAL_DIR = Path(__file__).resolve().parents[3] / "data" / "emails"
CASES = [
    (bank_b, "B人力銀行應徵履歷*.eml"),
    (part_c, "新夥伴應徵了您的職缺*.eml"),
    (talent_d, "【D人才網】應徵履歷*.eml"),
]


@pytest.mark.parametrize(("parser", "pattern"), CASES, ids=["B", "C", "D"])
def test_all_real_emails_parse(parser, pattern: str) -> None:  # type: ignore[no-untyped-def]
    files = sorted(REAL_DIR.glob(pattern))
    if not files:
        pytest.skip("本機沒有真實信件")
    for path in files:
        mail = read_eml(path.read_bytes())
        assert parser.matches(mail.subject, mail.sender), path.name
        raw = parser.extract_raw(mail.body_html or "")
        r = parser.to_resume(raw, mail.received_at)
        assert r.name and r.email and r.phone and r.platform_title, path.name
        assert "未對應" not in parser.unused_fields(raw).values(), path.name
