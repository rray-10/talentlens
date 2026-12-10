# A 人力銀行：通知信只有 HTML 有內容（純文字版只寫「請使用支援 HTML 的郵件軟體」）。
#
# 兩段式：
#   extract_raw()  第 1 段，照原樣抓出所有欄位，欄位名稱不改（含敏感欄位，只存在記憶體）
#   to_resume()    第 2 段，對應成共同格式；敏感欄位在這裡丟掉，沒用到的欄位列在 unused_fields()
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
from ..models import Language, ParsedResume, WorkExperience
from ._table import RawRecord, extract_rows, unused

SOURCE = "A 人力銀行"

_NAME_BLOCK = re.compile(
    r"<a [^>]*font-size:18px[^>]*>(?P<name>.*?)</a>(?P<rest>.*?)<br>.*?"
    r"應徵快照：(?P<applied>[\d/]+ [\d:]+).*?代碼：(?P<code>\d+)",
    re.DOTALL,
)
_EXP_HEADER = re.compile(r"^(?P<head>.+?)\s+(?P<start>\d{4}/\d{1,2})～(?P<end>仍在職|\d{4}/\d{1,2})")

# 第 2 段刻意不使用的欄位，以及原因
SENSITIVE = {
    "姓名列": "含年齡與性別",
    "個人資料.基本資料": "民國出生年（年次）",
}
_REASONS = {
    **SENSITIVE,
    "摘要.希望職稱": "與「求職者希望條件.希望職稱」相同",
    "摘要.總年資": "與「工作經歷.總年資」相同",
    "摘要.最近工作": "工作經歷已有完整資料",
    "摘要.最高學歷": "與「教育背景.最高」相同",
    "求職者希望條件.希望職稱": "schema 沒有對應欄位",
    "求職者希望條件.遠端工作": "schema 沒有對應欄位",
    "求職者希望條件.出差外派": "schema 沒有對應欄位（評分「客服系統導入顧問」需要，待 migration）",
}
_USED: dict[str, set[str] | None] = {
    "表頭": {"應徵職務", "自我推薦", "姓名", "應徵快照", "代碼"},
    "摘要": {"E-mail", "聯絡電話", "居住地"},
    "個人資料": {"英文姓名", "就業狀態", "持有駕照"},
    "求職者希望條件": {"工作性質", "希望待遇", "可上班日", "希望地點"},
    "工作經歷": {"總年資"},
    "教育背景": None,  # 全部使用
    "語文能力": None,
    "技能專長": {"擅長工具", "認證資格", "持有駕照"},
    "自傳": {"自傳", "個人連結"},
}


def matches(subject: str, sender: str) -> bool:
    return "bank-a.example.com" in sender and subject.startswith("A人力銀行應徵履歷")


def extract_raw(body_html: str) -> RawRecord:
    raw = extract_rows(body_html, first_section="摘要", experience_section="工作經歷")
    name_match = _NAME_BLOCK.search(body_html)
    if name_match:
        raw.sections["表頭"].update(
            姓名=html_to_text(name_match["name"]),
            姓名列=html_to_text(name_match["rest"]),
            應徵快照=name_match["applied"],
            代碼=name_match["code"],
        )
    return raw


def _to_experience(item: dict[str, str]) -> WorkExperience:
    exp = WorkExperience(
        industry=clean(item.get("產業類別")),
        company_size=clean(item.get("公司規模")),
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


def parse_languages(section: dict[str, str]) -> list[Language]:
    """「聽/中等、說/略懂、讀/中等、寫/略懂」（A、B 相同寫法）"""
    result = []
    for language, text in section.items():
        levels = dict(re.findall(r"([聽說讀寫])/([^、\s]+)", text))
        result.append(Language(language, levels.get("聽"), levels.get("說"), levels.get("讀"), levels.get("寫")))
    return result


def to_resume(raw: RawRecord, received_at: datetime) -> ParsedResume:
    head = raw.sections.get("表頭", {})
    personal = raw.sections.get("個人資料", {})
    wish = raw.sections.get("求職者希望條件", {})
    edu = raw.sections.get("教育背景", {})
    skills = raw.sections.get("技能專長", {})
    bio = raw.sections.get("自傳", {})

    salary_raw = clean(wish.get("希望待遇"))
    negotiable, amount = parse_salary(salary_raw)
    education = parse_education(edu.get("最高") or raw.get("摘要", "最高學歷"))
    other_edu = [f"{k}：{v}" for k, v in edu.items() if k != "最高"]
    experiences = [_to_experience(item) for item in raw.experiences]
    range_match = re.match(r"([\d~]+年|無工作經驗)", raw.get("工作經歷", "總年資") or "")
    applied = head.get("應徵快照")

    resume = ParsedResume(
        source=SOURCE,
        platform_title=clean(head.get("應徵職務")),
        applied_at=datetime.strptime(applied, "%Y/%m/%d %H:%M").strftime("%Y-%m-%d %H:%M:%S") if applied else None,
        platform_code=clean(head.get("代碼")),
        name=clean(head.get("姓名")),
        english_name=clean(personal.get("英文姓名")),
        email=normalize_email(raw.get("摘要", "E-mail")),
        phone=normalize_phone(raw.get("摘要", "聯絡電話")),
        residence=clean(raw.get("摘要", "居住地")),
        employment_status=clean(personal.get("就業狀態")),
        work_type=clean(wish.get("工作性質")),
        expected_salary=salary_raw,
        salary_negotiable=negotiable,
        expected_salary_amount=amount,
        available_date=clean(wish.get("可上班日")),
        desired_location=clean(wish.get("希望地點")),
        other_education="\n".join(other_edu) or None,
        experience_range=range_match.group(1) if range_match else None,
        experience_min_years=full_time_years(experiences, received_at.date()),
        experiences=experiences,
        skills=split_list(skills.get("擅長工具")),
        languages=parse_languages(raw.sections.get("語文能力", {})),
        certificates=clean(skills.get("認證資格")),
        driving_license=clean(personal.get("持有駕照") or skills.get("持有駕照")),
        links=clean(bio.get("個人連結")),
        cover_letter=clean(head.get("自我推薦")),
        autobiography=strip_footer(bio.get("自傳")),
        **education,
    )
    resume.warnings = detect_injection(resume.cover_letter, resume.autobiography)
    return resume


def unused_fields(raw: RawRecord) -> dict[str, str]:
    return unused(raw, _USED, _REASONS)
