# 平台的「簡短通知」：純文字、一行一項「標籤：內容」，只有摘要（或只有姓名與職缺），完整履歷要到平台下載。
# 例：A「有新夥伴應徵您的職缺…請登入招募平台查看履歷」、B「應徵通知／應徵者：／工作年資：」、
#     D「應徵履歷／候選人：／學歷：／工作經歷：」，以及同事用純文字轉寄的同類摘要。
# 舊版表格解析器讀不到姓名時才會用到這裡（store._parse）。不經過 AI。
from __future__ import annotations

import re
from datetime import datetime

from ..fields import clean, detect_injection, normalize_email, normalize_phone, parse_education, parse_month, split_list
from ..models import ParsedResume, WorkExperience

SOURCES = {
    "bank-a.example.com": "A 人力銀行",
    "bank-b.example.com": "B 人力銀行",
    "parttime-c.example.com": "C 打工平台",
    "talent-d.example.com": "D 人才網",
}

_LINE = re.compile(r"^\s*(?P<key>[^:：\s][^:：]{0,9})\s*[:：]\s*(?P<value>.+?)\s*$")
# 同一個意思，各平台用不同標籤
_KEYS = {
    "name": ("應徵者", "候選人", "姓名"),
    "title": ("職缺", "職缺名稱", "應徵職缺", "應徵職務"),
    "department": ("部門",),
    "applied": ("應徵時間", "應徵日期"),
    "years": ("工作年資", "年資", "目前年資"),
    "education": ("學歷",),
    "skills": ("技能", "專長", "擅長項目", "主要技能"),
    "experience": ("工作經歷", "最近經歷", "相關經歷"),
    "summary": ("履歷摘要", "自我介紹", "簡短自我介紹"),
    "link": ("履歷連結", "查看完整履歷"),
    "email": ("電子郵件", "Email", "可聯絡信箱"),
    "phone": ("聯絡電話", "手機"),
}
_DATE = re.compile(r"(\d{4})/(\d{1,2})/(\d{1,2})(?:\s+(\d{1,2}):(\d{2}))?")
_YEARS = re.compile(r"(\d+)\s*年")
# 「遠山顧問｜專案經理｜2019/06–2026/10」
_EXP = re.compile(r"^(?P<company>[^｜|]+)[｜|](?P<title>[^｜|]+)[｜|]\s*(?P<start>\d{4}/\d{1,2})\s*[–~\-－—]\s*(?P<end>\d{4}/\d{1,2}|仍在職|至今)?")


def source_of(sender: str) -> str | None:
    return next((name for domain, name in SOURCES.items() if domain in sender), None)


def extract(text: str) -> dict[str, str]:
    """抓出第一次出現的各標籤；未知標籤略過（敏感欄位因此也不會被取用）。"""
    found: dict[str, str] = {}
    for line in text.splitlines():
        match = _LINE.match(line)
        if not match:
            continue
        key = match["key"].strip()
        for field, labels in _KEYS.items():
            if key in labels and field not in found:
                found[field] = match["value"]
    return found


def _experience(raw: str | None) -> list[WorkExperience]:
    match = _EXP.match(raw or "")
    if not match:
        return []
    end = match["end"]
    current = end in (None, "仍在職", "至今")
    return [WorkExperience(
        company=clean(match["company"]), title=clean(match["title"]),
        start_month=parse_month(match["start"]),
        end_month=None if current else parse_month(end or ""), is_current=current,
    )]


def to_resume(text: str, source: str, received_at: datetime) -> ParsedResume:
    found = extract(text)
    applied = _DATE.search(found.get("applied", ""))
    applied_at = None
    if applied:
        y, m, d, hh, mm = applied.groups()
        applied_at = f"{int(y):04d}-{int(m):02d}-{int(d):02d} {int(hh or 0):02d}:{int(mm or 0):02d}:00"
    years = _YEARS.search(found.get("years", ""))
    title = clean(found.get("title"))
    resume = ParsedResume(
        source=source,
        platform_title=title,
        applied_at=applied_at,
        name=clean(found.get("name")),
        email=normalize_email(found.get("email")),
        phone=normalize_phone(found.get("phone")),
        experience_range=f"{years.group(1)}年" if years else None,
        experiences=_experience(found.get("experience")),
        skills=split_list(found.get("skills")),
        links=clean(found.get("link")),
        cover_letter=clean(found.get("summary")),
        **parse_education(found.get("education")),
    )
    # 平台通知只寫總年資，沒有全職／兼職之分：不填正職年資，交給 HR 看完整履歷判斷
    resume.manual_fill = True
    if found.keys() <= {"name", "title", "department", "applied", "link"}:
        resume.warnings.append(f"這封只是應徵通知，沒有履歷內容：請到 {source} 平台下載完整履歷後補填")
    else:
        resume.warnings.append(f"平台通知只有履歷摘要：完整履歷請到 {source} 平台查看，年資需人工確認")
    resume.warnings += detect_injection(resume.cover_letter)
    return resume
