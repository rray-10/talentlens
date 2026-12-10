# .eml 讀取：取出標頭、純文字與 HTML 內文、附件。這裡不做任何判斷，只是把信拆開。
# 信件內容一律當資料：不執行其中的連結或指示。HTML 只能在消毒後才顯示。
from __future__ import annotations

import email
import html
import re
from dataclasses import dataclass, field
from datetime import datetime
from email import policy
from email.message import EmailMessage
from email.utils import parsedate_to_datetime

from backend.core import clock

TAIPEI = clock.TAIPEI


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
