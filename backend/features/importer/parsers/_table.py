# A、B 人力銀行共用的版型：一列一個「標籤｜內容」，■ 開頭的整列是區塊標題，經歷區塊內的其他整列是單段經歷的標題。
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..eml import html_to_text

_ROW = re.compile(r"<tr>(.*?)</tr>", re.DOTALL)
_CELL = re.compile(r"<td[^>]*>(.*?)</td>", re.DOTALL)


@dataclass
class RawRecord:
    """第 1 段的結果：區塊 → {欄位名稱: 原文}，以及每段工作經歷的原文。各來源共用。"""

    sections: dict[str, dict[str, str]] = field(default_factory=dict)
    experiences: list[dict[str, str]] = field(default_factory=list)

    def get(self, section: str, key: str) -> str | None:
        return self.sections.get(section, {}).get(key)

    def flat(self) -> dict[str, dict[str, str]]:
        """寫入原始欄位表用：經歷展開成「工作經歷1」「工作經歷2」…"""
        result = dict(self.sections)
        for index, item in enumerate(self.experiences, start=1):
            result[f"工作經歷{index}"] = item
        return result


def extract_rows(body_html: str, first_section: str, experience_section: str,
                 header_keys: tuple[str, ...] = ("應徵職務", "自我推薦")) -> RawRecord:
    """沒有標籤的列（例如 B 的「男性 | 29歲 | 仍在職」）存成「_1」「_2」…，原樣保留，交給第 2 段判斷。"""
    raw = RawRecord(sections={"表頭": {}})
    section = first_section
    current_exp: dict[str, str] | None = None
    for row in _ROW.findall(body_html):
        cells = _CELL.findall(row)
        if len(cells) == 1 and "colspan" in row:
            title = html_to_text(cells[0])
            if title.startswith("■"):
                section = re.sub(r"\s+", "", title.lstrip("■"))  # 「自　　傳」→「自傳」
                current_exp = None
            elif section == experience_section:
                current_exp = {"標題": title.lstrip("▍").strip()}
                raw.experiences.append(current_exp)
            continue
        if len(cells) != 2 or "color:#666" not in row:
            continue
        key = html_to_text(cells[0]).rstrip("：:")
        value = html_to_text(cells[1])
        target = current_exp if current_exp is not None else raw.sections.setdefault(section, {})
        if key in header_keys:
            target = raw.sections["表頭"]
        elif not key:
            key = f"_{sum(1 for k in target if k.startswith('_')) + 1}"
        target[key] = value
    return raw


def unused(raw: RawRecord, used: dict[str, set[str] | None], reasons: dict[str, str]) -> dict[str, str]:
    """列出第 1 段抓到、第 2 段沒有使用的欄位與原因。"""
    result: dict[str, str] = {}
    for section, values in raw.sections.items():
        keys = used.get(section, set())
        for key in values:
            if keys is None or key in keys:
                continue
            path = key if section == "表頭" else f"{section}.{key}"
            result[path] = reasons.get(path, "未對應")
    return result
