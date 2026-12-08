# 不是履歷的信：訪談規則「不要變成一筆新的候選人，但也不要默默略過，跟我說一聲」。
#   非應徵信：平台的職缺到期提醒等系統通知
#   非應徵信也包含公司同事之間的往來信（例如「候選人資料確認」），不是新的應徵
#   追問：應徵者回信問「有沒有收到」，掛到他原本的履歷下（履歷改回未讀）
from __future__ import annotations

import re

from .eml import RawEmail

_REPLY = re.compile(r"^\s*(Re|RE|回覆|答覆)\s*[:：]")
_PLATFORM_NOTICE = re.compile(r"^【[^】]*(職缺提醒|系統通知|帳務|到期)[^】]*】")
_COMPANY_DOMAIN = "company.example.com"
# 同事寄來、但屬於應徵的：內推、轉寄（交給 freeform／forward 處理）
_COLLEAGUE_APPLICATION = re.compile(r"^\s*(內推\s*[｜|]|(轉寄|FW|Fwd)\s*[:：])", re.IGNORECASE)
_PLATFORM_SENDERS = ("bank-a.example.com", "bank-b.example.com", "parttime-c.example.com", "talent-d.example.com")


def classify(mail: RawEmail) -> str | None:
    """回傳「非應徵信」「追問」，或 None（當作應徵信處理）。"""
    if _REPLY.match(mail.subject):
        return "追問"
    if any(domain in mail.sender for domain in _PLATFORM_SENDERS) and _PLATFORM_NOTICE.match(mail.subject):
        return "非應徵信"
    if _COMPANY_DOMAIN in mail.sender and not _COLLEAGUE_APPLICATION.match(mail.subject):
        return "非應徵信"
    return None


def sender_address(sender: str) -> str | None:
    match = re.search(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", sender)
    return match.group(0).lower() if match else None
