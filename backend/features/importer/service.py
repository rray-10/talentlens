# 手動上傳 .eml 的批次匯入（US-17）。
#
# 所有入口共用 store.import_eml（單一管線）：Message-ID 去重、追問掛回、同人同職缺的重複投遞、
# 平台解析器與寫入資料庫都在那裡完成。這裡只負責檔案檢查、逐封呼叫、交易與結果分類。
# 自動收信與資料夾批次匯入之後也應該呼叫 store.import_eml，不要另外寫一份流程。
from __future__ import annotations

import logging
import sqlite3
from dataclasses import dataclass, field
from typing import Iterable, List

from .store import _DEFAULT, ImportResult, import_eml

logger = logging.getLogger(__name__)

MAX_FILES = 50
MAX_FILE_BYTES = 10 * 1024 * 1024  # 10 MB

# 結果分類（與前端結果摘要對應）
NEW = "新增"
DUPLICATE = "已存在略過"
FOLLOWUP = "追問掛回"
SKIPPED = "略過"
UNREADABLE = "無法讀取"
# 不支援的格式每次都會重跑（補上解析器後自動處理），說明以此開頭
UNSUPPORTED_DETAIL = "尚未支援的信件格式"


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
    """把 store 的結果轉成前端摘要的分類與說明。"""
    outcome = result.outcome
    if outcome == "新增":
        return NEW, f"新增履歷 #{result.resume_id}"
    if outcome == "併入":
        return DUPLICATE, f"同一人投遞同一職缺，已併入履歷 #{result.resume_id}，新增一次投遞"
    if outcome == "已處理過":
        if result.resume_id is not None:
            if result.note == "追問":
                return DUPLICATE, f"此追問信先前已掛回履歷 #{result.resume_id}，本次未重複寫入"
            return DUPLICATE, f"此信件已匯入過（{result.note or '應徵'}），對應履歷 #{result.resume_id}"
        return DUPLICATE, f"此信件先前已處理過（{result.note or '未建立履歷'}），本次未重複寫入"
    if outcome.startswith("追問"):
        if result.resume_id is not None:
            return FOLLOWUP, f"掛回履歷 #{result.resume_id}"
        return SKIPPED, "找不到原應徵信，已記錄；匯入原應徵信後會自動重試掛回"
    if outcome == "非應徵信":
        return SKIPPED, f"非應徵信：{result.note or ''}"
    if outcome == "不支援的格式":
        return SKIPPED, f"{UNSUPPORTED_DETAIL}，未寫入：{result.note or ''}"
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
        summary.results.append(import_one(conn, name, raw, imported_by=user_id))
    return summary


def import_one(
    conn: sqlite3.Connection,
    name: str,
    raw: bytes,
    *,
    imported_by: int | None,
    client: object = _DEFAULT,
) -> FileResult:
    """匯入一封信並提交；失敗時回滾，只記在結果中（不影響同批其他信）。

    imported_by 為 None 代表自動收信（同步信件、每日排程），processed_messages.via 會記為「自動收信」。
    """
    try:
        result = import_eml(conn, raw, imported_by=imported_by, client=client)
        conn.commit()
        outcome, detail = _classify(result)
        return FileResult(name, outcome, detail)
    except sqlite3.Error:
        conn.rollback()
        logger.exception("匯入信件寫入失敗")
        return FileResult(name, UNREADABLE, "寫入資料庫失敗")
    except Exception as exc:  # noqa: BLE001 - 單封失敗不影響整批，原因顯示給 HR
        conn.rollback()
        logger.exception("匯入信件失敗")
        return FileResult(name, UNREADABLE, f"無法讀取（{type(exc).__name__}）")
