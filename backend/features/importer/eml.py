# .eml 讀取與解析。兩組用途並存：
# - parse_eml（US-17 手動匯入、ingest_eml）：只讀標頭與純文字內文，HTML 內文不保存也不顯示。
# - read_eml（自動收信、store、轉寄還原、解析器）：取出標頭、純文字與 HTML 內文、附件，這裡不做判斷。
# 信件內容一律當資料：不執行其中的連結或指示。HTML 只能在消毒後才顯示。
from __future__ import annotations

import email
import email.policy
import html
import re
from dataclasses import dataclass, field
from datetime import datetime
from email import policy
from email.message import EmailMessage
from email.utils import getaddresses, parsedate_to_datetime

from backend.core import clock

TAIPEI = clock.TAIPEI

_EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


# ---------------------------------------------------------------------------
# read_eml：完整拆信（標頭、純文字、HTML、附件）
# ---------------------------------------------------------------------------


@dataclass
class Attachment:
    file_name: str
    mime_type: str
    data: bytes


@dataclass
class RawEmail:
    message_id: str
    subject: str
    sender: str
    received_at: datetime  # 台北時間
    body_text: str | None
    body_html: str | None
    attachments: list[Attachment] = field(default_factory=list)


def read_eml(raw: bytes) -> RawEmail:
    msg: EmailMessage = email.message_from_bytes(raw, policy=policy.default)  # type: ignore[assignment]
    text_part = msg.get_body(("plain",))
    html_part = msg.get_body(("html",))
    attachments = [
        Attachment(part.get_filename() or "", part.get_content_type(), part.get_payload(decode=True) or b"")
        for part in msg.iter_attachments()
        if part.get_filename()
    ]
    return RawEmail(
        message_id=str(msg["Message-ID"] or "").strip(),
        subject=str(msg["Subject"] or ""),
        sender=str(msg["From"] or ""),
        received_at=parsedate_to_datetime(str(msg["Date"])).astimezone(TAIPEI),
        body_text=text_part.get_content() if text_part else None,
        body_html=html_part.get_content() if html_part else None,
        attachments=attachments,
    )


def html_to_text(fragment: str) -> str:
    """把一小段 HTML 轉成純文字：<br> 變換行、移除所有標籤、還原 &amp; 等字元。"""
    text = re.sub(r"<br\s*/?>", "\n", fragment, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", "", text)
    return html.unescape(text).strip()


# ---------------------------------------------------------------------------
# parse_eml：手動匯入用的精簡解析（不保存 HTML）
# ---------------------------------------------------------------------------


class EmlError(ValueError):
    """信件無法讀取（格式錯、缺少必要標頭）。訊息會顯示在匯入結果中。"""


@dataclass(frozen=True)
class ParsedEml:
    message_id: str
    sender_email: str
    subject: str
    received_at: str  # 台北時間 YYYY-MM-DD HH:MM:SS（取 Date 標頭）
    body_text: str
    is_followup: bool  # 主旨為 Re: 開頭，掛回既有履歷


def _body_text(msg: EmailMessage) -> str:
    part = msg.get_body(preferencelist=("plain",))
    if part is None:
        return ""
    try:
        return part.get_content().strip()
    except (LookupError, UnicodeDecodeError, ValueError):
        return ""


def parse_eml(raw: bytes) -> ParsedEml:
    try:
        msg = email.message_from_bytes(raw, policy=email.policy.default)
    except Exception as exc:  # noqa: BLE001 - 任何解析錯誤都當作無法讀取
        raise EmlError("不是有效的 .eml 檔案") from exc

    message_id = str(msg.get("Message-ID", "")).strip().strip("<>").strip()
    if not message_id:
        raise EmlError("缺少 Message-ID，無法去重")

    addresses = getaddresses([str(msg.get("From", ""))])
    sender = next((addr for _, addr in addresses if _EMAIL_RE.fullmatch(addr.strip())), "")
    if not sender:
        raise EmlError("缺少寄件人 Email")

    date_header = msg.get("Date")
    if date_header is None:
        raise EmlError("缺少 Date 標頭")
    try:
        received = parsedate_to_datetime(str(date_header))
    except (TypeError, ValueError) as exc:
        raise EmlError("Date 標頭格式不正確") from exc
    if received.tzinfo is None:
        raise EmlError("Date 標頭沒有時區")
    received_taipei: datetime = received.astimezone(clock.TAIPEI)

    subject = str(msg.get("Subject", "")).strip()
    return ParsedEml(
        message_id=message_id,
        sender_email=sender.strip().lower(),
        subject=subject,
        received_at=received_taipei.strftime(clock.TIME_FORMAT),
        body_text=_body_text(msg),
        is_followup=subject.lower().startswith("re:"),
    )
