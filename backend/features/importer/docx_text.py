# 讀 Word（.docx）的純文字：docx 其實是 zip 壓縮檔，內文在 word/document.xml。只用 Python 內建功能，不需另外安裝套件。
from __future__ import annotations

import io
import re
import zipfile
from html import unescape

from .attachments import zip_problem

_PARAGRAPH = re.compile(r"<w:p[ >].*?</w:p>", re.DOTALL)
_TEXT = re.compile(r"<w:t(?: [^>]*)?>(.*?)</w:t>", re.DOTALL)
_MAX_BYTES = 10 * 1024 * 1024  # 與附件上限一致


def docx_to_text(data: bytes) -> str:
    """一個段落一行；表格的每一格也是段落，所以表格內容一樣會出現。讀不了就回傳空字串。"""
    if len(data) > _MAX_BYTES or zip_problem(data):  # 壓縮炸彈、加密或檔案數異常都不讀
        return ""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            info = archive.getinfo("word/document.xml")
            if info.file_size > _MAX_BYTES:  # 防止壓縮炸彈
                return ""
            xml = archive.read(info).decode("utf-8", errors="replace")
    except (zipfile.BadZipFile, KeyError):
        return ""
    lines = []
    for paragraph in _PARAGRAPH.findall(xml):
        text = unescape("".join(_TEXT.findall(paragraph))).strip()
        if text:
            lines.append(text)
    return "\n".join(lines)
