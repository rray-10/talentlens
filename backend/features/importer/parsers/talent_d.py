# D 人才網：外籍、僑外生、新住民為主。以小標題（<h4>）分區塊，區塊內一行一項「標籤: 內容」。
# 含國籍、出生日期、身份別，一律不取。工作經驗常常只寫年份，正職年資無法計算。
from __future__ import annotations

import re
from datetime import datetime

from ..eml import html_to_text
from ..fields import (
    clean,
    detect_injection,
    normalize_email,
    normalize_phone,
    parse_education,
    parse_salary,
    split_list,
    strip_footer,
)
from ..models import Language, ParsedResume, WorkExperience
from ._table import RawRecord, unused

SOURCE = "D 人才網"

_TITLE = re.compile(r"職缺名稱[：:]\s*(?P<title>[^<]+)")
_PROFILE = re.compile(r'<p><b style="font-size:18px">(?P<name>.*?)</b>(?P<rest>.*?)</p>', re.DOTALL)
# 區塊內容到下一個 <h4> 或頁尾灰字為止（工作經驗可能分成好幾個 <p>）
_SECTION = re.compile(r"<h4>(?P<title>.*?)</h4>(?P<body>.*?)(?=<h4>|<p style=|</body>|$)", re.DOTALL)
_LABELED = re.compile(r"^(?P<key>[^:：]{1,10})\s*[:：]\s*(?P<value>.*)$")
_EXP_ITEM = re.compile(r"<b>(?P<head>.*?)</b>(?:<br>)?(?P<desc>.*?)(?=<b>|$)", re.DOTALL)
_EXP_HEADER = re.compile(r"^(?:(?P<country>[^－]+)－)?(?P<company>.+?)\s*[：:]\s*(?P<title>.+?)\s*[(（](?P<period>[^)）]*)[)）]\s*$")
_LANG_LEVEL = re.compile(r"([聽說讀寫])[：:]\s*([^|｜\s]+)")

SENSITIVE = {
    "基本資料.國籍": "國籍",
    "基本資料.出生日期": "出生日期",
    "基本資料.身份別": "身份別（新住民、僑外生等，等同國籍與出身）",
}
_REASONS = {
    **SENSITIVE,
    "求職條件.應徵類別": "平台自行歸類，與應徵職缺重複",
}
_USED: dict[str, set[str] | None] = {
    "表頭": {"應徵職缺", "姓名", "英文姓名", "學歷摘要"},
    "基本資料": {"駕照", "就業狀態"},
    "聯絡方式": None,
    "求職條件": {"職務類別", "希望工作地", "可到職日", "希望待遇"},
    "學歷": None,
    "技能專長": None,
    "語言能力": None,
    "自傳與備註": None,
}
_WORK_TYPE = {"正職": "全職", "全職": "全職", "兼職": "兼職", "實習": "實習"}


def matches(subject: str, sender: str) -> bool:
    return "talent-d.example.com" in sender and subject.startswith("【D人才網】應徵履歷")


def extract_raw(body_html: str) -> RawRecord:
    raw = RawRecord(sections={"表頭": {}})
    head = raw.sections["表頭"]
    title = _TITLE.search(body_html)
    if title:
        head["應徵職缺"] = html_to_text(title["title"])
    profile = _PROFILE.search(body_html)
    if profile:
        head["姓名"] = html_to_text(profile["name"])
        lines = [x.strip() for x in html_to_text(profile["rest"]).splitlines() if x.strip()]
        if lines:
            head["英文姓名"] = lines[0]
        if len(lines) > 1:
            head["學歷摘要"] = lines[1]
    for match in _SECTION.finditer(body_html):
        name = html_to_text(match["title"])
        if name == "工作經驗":
            for item in _EXP_ITEM.finditer(match["body"]):
                raw.experiences.append({"標題": html_to_text(item["head"]), "內容": html_to_text(item["desc"])})
            continue
        section: dict[str, str] = raw.sections.setdefault(name, {})
        body = re.sub(r"</p>\s*<p>", "<br>", match["body"])
        for index, line in enumerate(x.strip() for x in html_to_text(body).splitlines()):
            if not line:
                continue
            labeled = _LABELED.match(line)
            # 語言能力「中文－聽：中等 | …」不是「標籤: 內容」，整行保留
            if labeled and name != "語言能力":
                section[labeled["key"].strip()] = labeled["value"].strip()
            else:
                section[f"_{index + 1}"] = line
    return raw


def _to_experience(item: dict[str, str]) -> WorkExperience:
    exp = WorkExperience(description=clean(item.get("內容")))
    match = _EXP_HEADER.match(item.get("標題", ""))
    if not match:
        exp.company = clean(item.get("標題"))
        return exp
    exp.company, exp.title = clean(match["company"]), clean(match["title"])
    # 只有年份（例如「2024年」）：起訖月份未知，不填，避免算出錯誤的年資
    return exp


def _languages(section: dict[str, str]) -> list[Language]:
    result = []
    for line in section.values():
        language, _, rest = line.partition("－")
        levels = dict(_LANG_LEVEL.findall(rest))
        if language:
            result.append(Language(language.strip(), levels.get("聽"), levels.get("說"), levels.get("讀"), levels.get("寫")))
    return result


def to_resume(raw: RawRecord, received_at: datetime) -> ParsedResume:
    head = raw.sections.get("表頭", {})
    basic = raw.sections.get("基本資料", {})
    contact = raw.sections.get("聯絡方式", {})
    wish = raw.sections.get("求職條件", {})
    educations = list(raw.sections.get("學歷", {}).values())
    salary_raw = clean(wish.get("希望待遇"))
    negotiable, amount = parse_salary(salary_raw)
    experiences = [_to_experience(item) for item in raw.experiences]
    periods = [re.sub(r"\s+", "", m["period"]) for item in raw.experiences
               if (m := _EXP_HEADER.match(item.get("標題", "")))]

    resume = ParsedResume(
        source=SOURCE,
        platform_title=clean(head.get("應徵職缺")),
        name=clean(head.get("姓名")),
        english_name=clean(head.get("英文姓名")),
        email=normalize_email(contact.get("Email")),
        phone=normalize_phone(contact.get("電話")),
        contact_time=clean(contact.get("聯絡時間")),
        employment_status=clean(basic.get("就業狀態")),
        driving_license=clean(basic.get("駕照")),
        work_type=_WORK_TYPE.get(wish.get("職務類別", "").strip()),
        expected_salary=salary_raw,
        salary_negotiable=negotiable,
        expected_salary_amount=amount,
        available_date=clean(wish.get("可到職日")),
        desired_location=clean(wish.get("希望工作地")),
        other_education="\n".join(educations[1:]) or None,
        experience_range="、".join(periods) or None,  # 原文年份，如「2024年」
        experience_min_years=None,  # 只有年份，無法判斷正職年資；交給人工確認
        experiences=experiences,
        skills=[s for v in raw.sections.get("技能專長", {}).values() for s in split_list(v)],
        languages=_languages(raw.sections.get("語言能力", {})),
        autobiography=strip_footer("\n".join(raw.sections.get("自傳與備註", {}).values())),
        **parse_education(educations[0] if educations else head.get("學歷摘要")),
    )
    resume.warnings = detect_injection(resume.autobiography)
    if raw.experiences:
        resume.warnings.append("工作經驗只有年份，正職年資需人工確認")
    return resume


def unused_fields(raw: RawRecord) -> dict[str, str]:
    return unused(raw, _USED, _REASONS)
