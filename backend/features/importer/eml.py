# .eml 讀取（read_eml）：完整拆信（標頭、純文字與 HTML 內文、附件），供 store / parsers / forward 使用。
# 這裡不做任何判斷，只是把信拆開；信件內容一律當資料：不執行其中的連結或指示。
from __future__ import annotations

import email
import html
import re
from html.parser import HTMLParser
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from email import policy
from email.message import EmailMessage
from email.utils import parsedate_to_datetime

TAIPEI = timezone(timedelta(hours=8))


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


# ---- HTML 清洗（隱藏文字、腳本、不可見字元）----
# 白底白字、字級 0、display:none 等「看不見」的文字不能進入解析內容，否則可以用來夾帶給 AI 的指令。

_HIDDEN_STYLE = re.compile(
    r"display\s*:\s*none|visibility\s*:\s*hidden|opacity\s*:\s*0(?![.\d])"
    r"|font-size\s*:\s*0(?![.\d])|font-size\s*:\s*0(px|pt|em|rem)\b|text-indent\s*:\s*-\d{3,}",
    re.IGNORECASE,
)
# 白字只在「沒有任何背景色」時才視為隱藏（白底白字）；深色背景上的白字是正常可見的內容。
_WHITE_TEXT = re.compile(r"color\s*:\s*(#fff(fff)?|white)\b", re.IGNORECASE)
_BACKGROUND = re.compile(r"background(-color)?\s*:", re.IGNORECASE)
_SKIP_TAGS = {"script", "style", "noscript", "iframe", "object", "embed", "head", "title", "template", "svg"}
_VOID_TAGS = {"br", "img", "hr", "meta", "link", "input", "wbr", "source", "col"}
_BLOCK_TAGS = {"p", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "table", "section", "article"}
_INVISIBLE = re.compile("[\u200b\u200c\u200d\u2060\ufeff\u00ad]")
_CONTROL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
# 常見的提示詞注入字句（只用來提醒 HR 與開發者，不會直接改寫內容）
_INJECTION_HINTS = re.compile(
    r"忽略(以上|上述|之前|前面|所有)|無視(以上|上述)|請你扮演|你現在是|系統提示|system prompt"
    r"|ignore (all |the )?(previous|above|prior) |disregard (all |the )?(previous|above)|you are now|as an ai",
    re.IGNORECASE,
)


@dataclass
class HtmlScan:
    text: str
    hidden_removed: int  # 被排除的「看不見」元素數（display:none、白底白字等；不含腳本、樣式等略過標籤）
    injection_hints: list[str]  # 可見內文中出現的可疑字句


class _VisibleText(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.stack: list[tuple[str, bool, bool]] = []  # (標籤, 是否隱藏或略過, 自身或祖先是否設定背景)
        self.hidden_removed = 0

    def _hidden(self) -> bool:
        return any(hidden for _, hidden, _ in self.stack)

    def _has_background(self) -> bool:
        return any(has_bg for _, _, has_bg in self.stack)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        values = {name.lower(): (value or "") for name, value in attrs}
        if tag in _VOID_TAGS:
            if tag == "br" and not self._hidden():
                self.parts.append("\n")
            return
        style = values.get("style", "")
        has_bg = bool(_BACKGROUND.search(style)) or self._has_background()
        white_on_plain = bool(_WHITE_TEXT.search(style)) and not has_bg
        styled_hidden = "hidden" in values or bool(_HIDDEN_STYLE.search(style)) or white_on_plain
        if styled_hidden and not self._hidden():
            self.hidden_removed += 1
        hidden = tag in _SKIP_TAGS or styled_hidden
        if tag in _BLOCK_TAGS and not hidden and not self._hidden():
            self.parts.append("\n")  # 區塊開頭換行，避免前後文字黏在一起
        self.stack.append((tag, hidden, has_bg))

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                if tag in _BLOCK_TAGS and not self._hidden():
                    self.parts.append("\n")
                break

    def handle_data(self, data: str) -> None:
        if not self._hidden():
            self.parts.append(data)


def scan_html(fragment: str) -> HtmlScan:
    """清洗 HTML：排除隱藏元素、腳本與註解，移除不可見字元，並找出可疑的提示詞字句。"""
    parser = _VisibleText()
    parser.feed(fragment)
    parser.close()
    text = _INVISIBLE.sub("", "".join(parser.parts))
    text = _CONTROL.sub("", text)
    text = re.sub(r"[ \t]+", " ", text)  # 保留全形空白（\u3000）
    text = re.sub(r"\n\s*\n\s*\n+", "\n\n", text).strip()
    hints = list(dict.fromkeys(match.group(0) for match in _INJECTION_HINTS.finditer(text)))
    return HtmlScan(text=text, hidden_removed=parser.hidden_removed, injection_hints=hints)


def has_injection_hint(text: str) -> bool:
    """一行文字是否含有注入句型（欄位過濾用）。"""
    return bool(_INJECTION_HINTS.search(text))


def scan_mail(mail: "RawEmail") -> HtmlScan:
    """清洗信件內文：HTML 內文優先，否則當純文字處理。回傳可見文字、排除的隱藏元素數與可疑字句。"""
    if mail.body_html:
        return scan_html(mail.body_html)
    return scan_html(f"<p>{html.escape(mail.body_text or '')}</p>")


def html_to_text(fragment: str) -> str:
    """把一小段 HTML 轉成純文字（會排除隱藏文字，見 scan_html）。"""
    return scan_html(fragment).text
