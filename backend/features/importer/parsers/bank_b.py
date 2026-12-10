# B 人力銀行：版型與 A 類似（標籤｜內容），但欄位名稱不同，且多了身高體重、婚姻兵役等敏感欄位。
# 只有 HTML 有內容。兩段式同 A。
from __future__ import annotations

import re
from datetime import datetime

from ..eml import html_to_text
from ..fields import (
    clean,
    detect_injection,
    full_time_years,
    normalize_email,
    normalize_phone,
    parse_education,
    parse_month,
    parse_salary,
    split_list,
    strip_footer,
)
from ..models import ParsedResume, WorkExperience
from ._table import RawRecord, extract_rows, unused
from .bank_a import parse_languages

SOURCE = "B 人力銀行"

_NAME_BLOCK = re.compile(r'<b style="font-size:18px">(?P<name>.*?)</b>\s*　?代碼\s*(?P<code>\d+)', re.DOTALL)
_EXP_HEADER = re.compile(
    r"^(?P<head>.+?)(?:（[^）]*）)?\s+(?P<start>\d{4}/\d{1,2})\s*~\s*(?P<end>仍在職|\d{4}/\d{1,2})"
)
_APPLIED = re.compile(r"應徵時間：(\d{4})/(\d{1,2})/(\d{1,2})")
_PROFILE_LINE = re.compile(r"(男性|女性)|\d+\s*歲")  # 「男性 | 29歲 | 仍在職」

SENSITIVE = {
    "基本資料.身高體重": "身高體重",
    "基本資料.婚姻兵役": "婚姻與兵役",
    # 「男性 | 29歲 | 仍在職」那一列的鍵是 _1/_2…，在 _sensitive_keys() 依內容判斷
}
_REASONS = {
    **SENSITIVE,
    "求職條件.理想職稱": "schema 沒有對應欄位",
    "求職條件.其他條件": "schema 沒有對應欄位（含出差意願，評分「客服系統導入顧問」需要，待 migration）",
    "求職條件.工作型態": "schema 沒有對應欄位（遠端意願）",
    "工作經驗.累計經驗": "平台自行歸類的職類年資，與實際經歷重複",
}
_USED: dict[str, set[str] | None] = {
    "表頭": {"應徵職務", "自我推薦", "姓名", "代碼"},
    "基本資料": {"聯絡方式", "聯絡電話", "電子郵件", "聯絡地址", "持有駕照"},
    "教育程度": None,
    "求職條件": {"履歷屬性", "期望薪資", "可上班日", "上班地點"},
    "工作經驗": {"累計年資"},
    "語文能力": None,
    "電腦專長": None,
    "專業證照": None,
    "自傳": None,
}


def matches(subject: str, sender: str) -> bool:
    return "bank-b.example.com" in sender and subject.startswith("B人力銀行應徵履歷")


def extract_raw(body_html: str) -> RawRecord:
    raw = extract_rows(body_html, first_section="基本資料", experience_section="工作經驗")
    name_match = _NAME_BLOCK.search(body_html)
    if name_match:
        raw.sections["表頭"].update(姓名=html_to_text(name_match["name"]), 代碼=name_match["code"])
    return raw


def sensitive_paths(raw: RawRecord) -> set[str]:
    """固定的敏感欄位，加上內容含性別或年齡的無標籤列。"""
    paths = set(SENSITIVE)
    for key, value in raw.sections.get("基本資料", {}).items():
        if key.startswith("_") and _PROFILE_LINE.search(value):
            paths.add(f"基本資料.{key}")
    return paths


def _profile(raw: RawRecord) -> tuple[str | None, str | None]:
    """回傳（應徵日期, 就業狀態）。就業狀態取自性別年齡那一列的最後一段，其餘丟棄。"""
    applied, status = None, None
    for key, value in raw.sections.get("基本資料", {}).items():
        if not key.startswith("_"):
            continue
        date_match = _APPLIED.search(value)
        if date_match:
            y, m, d = map(int, date_match.groups())
            applied = f"{y:04d}-{m:02d}-{d:02d} 00:00:00"
        elif _PROFILE_LINE.search(value):
            parts = [p.strip() for p in value.split("|")]
            status = next((p for p in parts if p and not _PROFILE_LINE.search(p)), None)
    return applied, status


def _to_experience(item: dict[str, str]) -> WorkExperience:
    industry_size = item.get("產業規模") or ""
    size = re.search(r"（([^）]*)）", industry_size)
    exp = WorkExperience(
        industry=clean(re.sub(r"（[^）]*）", "", industry_size)),
        company_size=size.group(1) if size else None,
        description=clean(item.get("工作內容")),
        employment_type=clean(item.get("工作性質")),
    )
    match = _EXP_HEADER.match(item.get("標題", ""))
    if not match:
        exp.company = clean(item.get("標題"))
        return exp
    company, _, title = match["head"].partition(" ")
    exp.company, exp.title = clean(company), clean(title)
    exp.start_month = parse_month(match["start"])
    if match["end"] == "仍在職":
        exp.is_current = True
    else:
        exp.end_month = parse_month(match["end"])
    return exp


def to_resume(raw: RawRecord, received_at: datetime) -> ParsedResume:
    head = raw.sections.get("表頭", {})
    basic = raw.sections.get("基本資料", {})
    wish = raw.sections.get("求職條件", {})
    educations = [v.lstrip("▍").strip() for v in raw.sections.get("教育程度", {}).values()]
    applied_at, employment_status = _profile(raw)

    salary_raw = clean(wish.get("期望薪資"))
    negotiable, amount = parse_salary(salary_raw)
    experiences = [_to_experience(item) for item in raw.experiences]
    range_match = re.match(r"([\d~]+年|無工作經驗)", raw.get("工作經驗", "累計年資") or "")

    resume = ParsedResume(
        source=SOURCE,
        platform_title=clean(head.get("應徵職務")),
        applied_at=applied_at,
        platform_code=clean(head.get("代碼")),
        name=clean(head.get("姓名")),
        email=normalize_email(basic.get("電子郵件")),
        phone=normalize_phone(basic.get("聯絡電話")),
        residence=clean(basic.get("聯絡地址")),
        employment_status=employment_status,
        contact_time=clean(basic.get("聯絡方式")),
        driving_license=clean(basic.get("持有駕照")),
        work_type=clean(wish.get("履歷屬性")),
        expected_salary=salary_raw,
        salary_negotiable=negotiable,
        expected_salary_amount=amount,
        available_date=clean(wish.get("可上班日")),
        desired_location=clean(wish.get("上班地點")),
        other_education="\n".join(educations[1:]) or None,
        experience_range=range_match.group(1) if range_match else None,
        experience_min_years=full_time_years(experiences, received_at.date()),
        experiences=experiences,
        skills=[s for v in raw.sections.get("電腦專長", {}).values() for s in split_list(v)],
        languages=parse_languages(raw.sections.get("語文能力", {})),
        certificates=clean("、".join(raw.sections.get("專業證照", {}).values())),
        cover_letter=clean(head.get("自我推薦")),
        autobiography=strip_footer("\n".join(raw.sections.get("自傳", {}).values())),
        **parse_education(educations[0] if educations else None),
    )
    resume.warnings = detect_injection(resume.cover_letter, resume.autobiography)
    return resume


def unused_fields(raw: RawRecord) -> dict[str, str]:
    result = unused(raw, _USED, _REASONS)
    sensitive = sensitive_paths(raw)
    for path in [p for p in result if p.startswith("基本資料._")]:
        if path in sensitive:
            result[path] = "含性別與年齡（就業狀態已取出）"
        else:
            del result[path]  # 「應徵時間」那一列，已用於 applied_at
    return result
