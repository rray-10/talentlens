# C 打工平台：只有姓名、生日＋性別、電話、Email、居住地，加上我們設的篩選題答案，幾乎沒有經歷。
# 基本資料是一行一項、沒有標籤，第 1 段照順序存成 _1、_2…，第 2 段依內容判斷是哪一種。
from __future__ import annotations

import re
from datetime import datetime

from ..eml import html_to_text
from ..fields import clean, detect_injection, normalize_email, normalize_phone
from ..models import ParsedResume
from ._table import RawRecord

SOURCE = "C 打工平台"

_PLATFORM_TIME = re.compile(r'text-align:right[^>]*>\s*(\d{4}/\d{2}/\d{2} \d{2}:\d{2})')
_APPLY_LINE = re.compile(r"<p>\s*(?P<name>[^<]+?)\s*應徵您的職缺「(?P<title>[^」]+(?:」[^「」]*?)?)」。?</p>")
_PROFILE = re.compile(r'<p><b style="font-size:18px">(?P<name>.*?)</b>(?P<rest>.*?)</p>', re.DOTALL)
_QA = re.compile(r"<p><b>(?P<q>.*?)</b><br>(?P<a>.*?)</p>", re.DOTALL)
_BIRTH_OR_GENDER = re.compile(r"\d{4}[/-]\d{1,2}[/-]\d{1,2}|(^|\s)[男女](\s|$)")
_SHIFT_QUESTION = re.compile(r"排班|時段")


def matches(subject: str, sender: str) -> bool:
    return "parttime-c.example.com" in sender and subject.startswith("新夥伴應徵了您的職缺")


def extract_raw(body_html: str) -> RawRecord:
    raw = RawRecord(sections={"表頭": {}, "基本資料": {}, "問答": {}})
    head = raw.sections["表頭"]
    time_match = _PLATFORM_TIME.search(body_html)
    if time_match:
        head["平台時間"] = time_match.group(1)
    apply = _APPLY_LINE.search(body_html)
    if apply:
        head["應徵職缺"] = html_to_text(apply["title"])
    profile = _PROFILE.search(body_html)
    if profile:
        head["姓名"] = html_to_text(profile["name"])
        lines = [line.strip() for line in html_to_text(profile["rest"]).splitlines() if line.strip()]
        for index, line in enumerate(lines, start=1):
            raw.sections["基本資料"][f"_{index}"] = line
    for qa in _QA.finditer(body_html):
        raw.sections["問答"][html_to_text(qa["q"])] = html_to_text(qa["a"])
    return raw


def sensitive_paths(raw: RawRecord) -> set[str]:
    return {f"基本資料.{k}" for k, v in raw.sections["基本資料"].items() if _BIRTH_OR_GENDER.search(v)}


def _classify(raw: RawRecord) -> dict[str, str]:
    """依內容判斷沒有標籤的基本資料：電話、Email、居住地。生日與性別那一行不取。"""
    found: dict[str, str] = {}
    for value in raw.sections["基本資料"].values():
        if _BIRTH_OR_GENDER.search(value):
            continue
        if "@" in value:
            found["email"] = value
        elif re.fullmatch(r"[\d\s\-+()]{8,}", value):
            found["phone"] = value
        else:
            found.setdefault("residence", value)
    return found


def to_resume(raw: RawRecord, received_at: datetime) -> ParsedResume:
    head = raw.sections["表頭"]
    qa = raw.sections["問答"]
    info = _classify(raw)
    title = clean(head.get("應徵職缺"))
    platform_time = head.get("平台時間")
    shifts = next((answer for question, answer in qa.items() if _SHIFT_QUESTION.search(question)), None)
    other_answers = [f"{q}\n{a}" for q, a in qa.items() if q != "自我介紹" and a != shifts]

    resume = ParsedResume(
        source=SOURCE,
        platform_title=title,
        applied_at=(datetime.strptime(platform_time, "%Y/%m/%d %H:%M").strftime("%Y-%m-%d %H:%M:%S")
                    if platform_time else None),
        name=clean(head.get("姓名")),
        email=normalize_email(info.get("email")),
        phone=normalize_phone(info.get("phone")),
        residence=clean(info.get("residence")),
        work_type="兼職" if title and "兼職" in title else None,
        available_shifts=clean(shifts),
        cover_letter=clean("\n\n".join(filter(None, [qa.get("自我介紹"), *other_answers]))),
        experience_min_years=None,  # C 打工平台沒有經歷資料，年資未知（不是 0）
    )
    resume.warnings = detect_injection(resume.cover_letter)
    return resume


def unused_fields(raw: RawRecord) -> dict[str, str]:
    return {path: "生日與性別" for path in sensitive_paths(raw)}
