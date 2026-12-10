# 匯入信件（US-17）：手動選取 .eml 批次匯入的 API 包裝。
#
# 單封信的處理全部交給 store.import_eml（與自動收信、資料夾批次匯入同一條流程）：
# 去重、追問掛回、解析、寫入三層資料、紀錄。這裡只負責批次上限、副檔名與大小檢查，
# 以及把 store 的結果分類成前端摘要的四種結果。
from __future__ import annotations

import logging
import sqlite3
from dataclasses import dataclass, field
from typing import Iterable, List

from . import store
from .store import ImportResult

logger = logging.getLogger(__name__)

MAX_FILES = 50
MAX_FILE_BYTES = 10 * 1024 * 1024  # 10 MB

# 結果分類（與前端結果摘要對應）
NEW = "新增"
DUPLICATE = "已存在略過"
FOLLOWUP = "追問掛回"
UNREADABLE = "無法讀取"


class ImportLimitError(ValueError):
    """整批超過數量上限，整批拒絕。"""


@dataclass
class FileResult:
    file_name: str
    outcome: str
    detail: str = ""


@dataclass
class ImportSummary:
    results: List[FileResult] = field(default_factory=list)

    def count(self, outcome: str) -> int:
        return sum(1 for r in self.results if r.outcome == outcome)


def _classify(result: ImportResult) -> tuple[str, str]:
    """store 的結果 → 前端的四種分類。非應徵信、不支援的格式、找不到原履歷的追問，
    前端沒有對應的分類，歸為「無法讀取」並在說明中寫出原因。"""
    if result.outcome in ("新增", "重複投遞"):
        detail = f"新增履歷 #{result.resume_id}"
        if result.outcome == "重複投遞":
            detail += f"（同一人投同一職缺，與 #{result.duplicate_of} 重複）"
        return NEW, detail
    if result.outcome == "已處理過":
        return DUPLICATE, f"此信件已處理過，對應履歷 #{result.resume_id}"
    if result.outcome == "追問":
        return FOLLOWUP, f"掛回履歷 #{result.resume_id}"
    if result.outcome == "非應徵信":
        return UNREADABLE, f"非應徵信，未建立候選人（主旨：{result.note}）"
    if result.outcome == "不支援的格式":
        return UNREADABLE, "不支援的格式"
    if result.outcome.startswith("追問"):
        return UNREADABLE, "找不到原應徵信，原應徵信匯入後可重新匯入此信"
    return UNREADABLE, result.error or "處理失敗"


def import_files(
    conn: sqlite3.Connection,
    files: Iterable[tuple[str, bytes]],
    *,
    user_id: int,
) -> ImportSummary:
    """手動匯入一批 .eml。超過 MAX_FILES 整批拒絕；其餘逐封處理，單封失敗只記在結果中。"""
    items = list(files)
    if len(items) > MAX_FILES:
        raise ImportLimitError(f"一次最多匯入 {MAX_FILES} 封，請分批")

    summary = ImportSummary()
    for name, raw in items:
        if not name.lower().endswith(".eml"):
            summary.results.append(FileResult(name, UNREADABLE, "副檔名不是 .eml"))
            continue
        if len(raw) > MAX_FILE_BYTES:
            summary.results.append(FileResult(name, UNREADABLE, "單檔超過 10 MB"))
            continue
        try:
            result = store.import_eml(conn, raw, imported_by=user_id)
        except (ValueError, TypeError):
            # 信件標頭讀不懂（缺 Date、Date 格式錯等）：store 在拆信階段就丟出，尚未寫入任何資料
            conn.rollback()
            summary.results.append(FileResult(name, UNREADABLE, "不是有效的 .eml 或缺少必要標頭"))
            continue
        except sqlite3.Error:
            conn.rollback()
            logger.exception("匯入信件寫入失敗")
            summary.results.append(FileResult(name, UNREADABLE, "寫入資料庫失敗"))
            continue
        outcome, detail = _classify(result)
        summary.results.append(FileResult(name, outcome, detail))
    return summary
