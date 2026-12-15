# 聯絡方式的格式驗證與正規化（規則見 ARCHITECTURE.md 第 25 節）。
# 寫入前一律經過這裡：格式不對就不存，並在警告中說明，不讓錯誤資料進入資料庫。
from __future__ import annotations

import re
import unicodedata

_EMAIL = re.compile(r"[a-z0-9](?:[a-z0-9._%+-]*[a-z0-9])?@[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)*\.[a-z]{2,}")
_MAX_EMAIL = 254


def normalize_email(raw: str | None) -> tuple[str | None, str | None]:
    """回傳 (正規化後的 Email, 不收的原因)。空值回傳 (None, None)。"""
    if raw is None or not raw.strip():
        return None, None
    value = unicodedata.normalize("NFKC", raw).strip().lower()
    if len(value) > _MAX_EMAIL or ".." in value or not _EMAIL.fullmatch(value):
        return None, f"Email 格式不正確，未存入：{raw.strip()[:60]}"
    return value, None


def normalize_phone(raw: str | None) -> tuple[str | None, str | None]:
    """只保留數字；+886 換成 0；手機為 09 開頭 10 碼，市話為 0 開頭 9–10 碼。回傳 (號碼, 不收的原因)。"""
    if raw is None or not raw.strip():
        return None, None
    value = unicodedata.normalize("NFKC", raw).strip()
    if value.startswith("+886"):
        value = "0" + value[4:].lstrip(" -")
    digits = re.sub(r"\D", "", value)
    if not digits.startswith("0") or not 9 <= len(digits) <= 10:
        return None, f"電話格式不正確，未存入：{raw.strip()[:30]}"
    if digits.startswith("09") and len(digits) != 10:
        return None, f"手機號碼應為 10 碼，未存入：{raw.strip()[:30]}"
    return digits, None
