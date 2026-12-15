# 同事轉寄：有些職缺用同事帳號開，通知信先到同事信箱再轉寄過來。
# 訪談規則：寄件者會變成同事，要從內文還原原本的平台；收件時間算原始投遞時間，不是轉寄時間。
from __future__ import annotations

import re
from dataclasses import dataclass, replace
from datetime import datetime

from .eml import TAIPEI, RawEmail, html_to_text

_FORWARD_SUBJECT = re.compile(r"^\s*(轉寄|FW|Fwd|FWD)\s*[:：]\s*", re.IGNORECASE)
# Outlook 中文版的轉寄標頭：寄件者／寄件日期／收件者／主旨，包在 <hr> 之後的一段裡
_HEADER_BLOCK = re.compile(r"<hr>\s*<p[^>]*>(?P<block>.*?寄件者:.*?)</p>\s*</div>", re.DOTALL)
_FIELD = re.compile(r"<b>(?P<key>[^<:]+):</b>\s*(?P<value>.*?)(?=<br>|$)", re.DOTALL)
# 純文字轉寄：「--- 轉寄郵件 ---」之後是原信摘要，第一行常是「寄件者：平台信箱」
_PLAIN_MARKER = re.compile(r"^-{2,}\s*(轉寄郵件|轉寄的郵件|Forwarded message)\s*-{2,}\s*$", re.MULTILINE | re.IGNORECASE)
_PLAIN_FIELD = re.compile(r"^\s*(寄件者|From|主旨|Subject)\s*[:：]\s*(.+?)\s*$", re.MULTILINE | re.IGNORECASE)
_DATE = re.compile(r"(\d{4})年(\d{1,2})月(\d{1,2})日\s*(上午|下午)?\s*(\d{1,2}):(\d{2})")


@dataclass
class Forwarded:
    original: RawEmail  # 還原後的原信（寄件者、主旨、時間、HTML 都是原信的）
    forwarded_by: str  # 轉寄的同事，例如「"Amy.Lin 林佳慧" <amy.lin@…>」


def parse_chinese_datetime(text: str) -> datetime | None:
    """「2026年10月3日 下午 08:30」→ 台北時間 datetime"""
    match = _DATE.search(text)
    if not match:
        return None
    year, month, day, half, hour, minute = match.groups()
    hour_24 = int(hour) % 12 + (12 if half == "下午" else 0) if half else int(hour)
    return datetime(int(year), int(month), int(day), hour_24, int(minute), tzinfo=TAIPEI)


def unwrap(mail: RawEmail) -> Forwarded | None:
    """是轉寄信就還原原信；不是（或格式認不出來）回傳 None。"""
    if not _FORWARD_SUBJECT.match(mail.subject):
        return None
    if not mail.body_html:
        return _unwrap_plain(mail)
    header = _HEADER_BLOCK.search(mail.body_html)
    if not header:
        return None
    fields = {m["key"].strip(): html_to_text(m["value"]) for m in _FIELD.finditer(header["block"])}
    sender, subject = fields.get("寄件者"), fields.get("主旨")
    if not sender or not subject:
        return None
    sent_at = parse_chinese_datetime(fields.get("寄件日期", "")) or mail.received_at
    original_html = mail.body_html[header.end():]
    original = replace(
        mail,
        sender=sender,
        subject=subject,
        received_at=sent_at,
        body_html=original_html,
        body_text=html_to_text(original_html),
    )
    return Forwarded(original=original, forwarded_by=mail.sender)


def _unwrap_plain(mail: RawEmail) -> Forwarded | None:
    """純文字轉寄：寄件者取內文的「寄件者：」，主旨沒寫就用外層主旨去掉 FW:。原始投遞時間無從得知，用轉寄時間。"""
    marker = _PLAIN_MARKER.search(mail.body_text or "")
    if not marker:
        return None
    body = (mail.body_text or "")[marker.end():]
    fields: dict[str, str] = {}
    for match in _PLAIN_FIELD.finditer(body):
        key = "寄件者" if match.group(1).lower() in ("寄件者", "from") else "主旨"
        fields.setdefault(key, match.group(2))
    if "寄件者" not in fields:
        return None
    original = replace(
        mail,
        sender=fields["寄件者"],
        subject=fields.get("主旨") or _FORWARD_SUBJECT.sub("", mail.subject),
        body_text=body,
        body_html=None,
    )
    return Forwarded(original=original, forwarded_by=mail.sender)
