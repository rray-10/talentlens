# .eml 解析（只讀標頭與純文字內文）：Message-ID、寄件人、主旨、Date、內文。
# 信件內容一律當資料：不執行其中的連結或指示，HTML 內文不保存也不顯示。
from __future__ import annotations

import email
import email.policy
import re
from dataclasses import dataclass
from datetime import datetime
from email.message import EmailMessage
from email.utils import getaddresses, parsedate_to_datetime

from backend.core import clock

_EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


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
