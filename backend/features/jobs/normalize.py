# 職缺名稱正規化（ARCHITECTURE.md 第 22.4 節）。別名表與履歷原文都用同一規則，才能比對。
import re
import unicodedata

_BRACKETS = re.compile(r"[（(\[【][^）)\]】]*[）)\]】]")
_PREFIXES = re.compile(r"^(全職|兼職|實習|徵|招募)[\-－—–:：]*")


def normalize_title(raw) -> str:
    text = unicodedata.normalize("NFKC", str(raw or "")).strip().lower()
    text = re.split(r"[|｜]", text, maxsplit=1)[0]  # 只保留第一段（去掉地點與補充）
    text = _BRACKETS.sub("", text).strip()
    while True:  # 反覆去掉開頭的職類前綴，例如「全職-」
        stripped = _PREFIXES.sub("", text, count=1).strip()
        if stripped == text:
            break
        text = stripped
    return re.sub(r"\s+", "", text)
