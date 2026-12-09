# 匯入信件（US-17）：手動選取 .eml 批次匯入。
#
# 逐封走與自動收信相同的流程（ingest_eml）：Message-ID 去重、Re: 追問掛回既有履歷、
# 其餘建立新履歷。目前尚未接上職缺對照與欄位解析，新履歷一律為「待指派」並標示「解析失敗」，
# 待 parsers 完成後再補。自動收信（之後串 Outlook MCP）也會呼叫 ingest_eml。
from __future__ import annotations

import hashlib
import logging
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, List, Optional

from backend import db
from backend.core import clock

from .eml import EmlError, ParsedEml, parse_eml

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


def _raw_path(message_id: str) -> Path:
    # 原始信件存在 data/emails/（不可公開存取，見 .gitignore）；檔名用雜湊，不含信件內容
    directory = db.ROOT / "data" / "emails"
    directory.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(message_id.encode("utf-8")).hexdigest()
    return directory / f"{digest}.eml"


def ingest_eml(
    conn: sqlite3.Connection,
    raw: bytes,
    *,
    imported_by: Optional[int],
    via: str,
) -> tuple[str, str]:
    """處理一封已讀取的信件，回傳（結果分類, 說明）。不 commit，由呼叫端決定交易邊界。

    via 為「匯入」或「自動收信」；via 為「匯入」時 imported_by 必填（資料表 CHECK 強制）。
    """
    parsed: ParsedEml = parse_eml(raw)

    # 既有資料的 message_id 可能保留尖括號（<...>），新信件已去掉，兩種寫法都要比對
    seen = conn.execute(
        "SELECT resume_id, processed_at, via FROM processed_messages WHERE message_id IN (?, ?)",
        (parsed.message_id, f"<{parsed.message_id}>"),
    ).fetchone()
    if seen is not None:
        return DUPLICATE, f"此信件已於 {seen['processed_at']}（{seen['via']}）處理過，對應履歷 #{seen['resume_id']}"

    raw_file = _raw_path(parsed.message_id)
    raw_file.write_bytes(raw)
    try:
        if parsed.is_followup:
            existing = conn.execute(
                "SELECT id FROM resumes WHERE email = ? ORDER BY received_at DESC LIMIT 1",
                (parsed.sender_email,),
            ).fetchone()
            if existing is not None:
                resume_id = int(existing["id"])
                _insert_email(conn, resume_id, "追問", parsed, raw_file, imported_by)
                _mark_processed(conn, parsed.message_id, "追問", resume_id, via, imported_by)
                return FOLLOWUP, f"掛回履歷 #{resume_id}"

        # 新履歷：尚未對照職缺、未解析欄位，因此待指派並標示解析失敗
        imported_at = clock.now_str() if imported_by is not None else None
        cur = conn.execute(
            "INSERT INTO resumes (received_at, email, parse_failed, imported_by, imported_at, updated_by) "
            "VALUES (?, ?, 1, ?, ?, ?)",
            (parsed.received_at, parsed.sender_email, imported_by, imported_at, imported_by),
        )
        resume_id = int(cur.lastrowid or 0)
        _insert_email(conn, resume_id, "應徵", parsed, raw_file, imported_by)
        _mark_processed(conn, parsed.message_id, "應徵", resume_id, via, imported_by)
        return NEW, f"新增履歷 #{resume_id}"
    except Exception:
        raw_file.unlink(missing_ok=True)
        raise


def _insert_email(
    conn: sqlite3.Connection,
    resume_id: int,
    kind: str,
    parsed: ParsedEml,
    raw_file: Path,
    imported_by: Optional[int],
) -> None:
    conn.execute(
        "INSERT INTO emails (resume_id, kind, message_id, subject, sender, body_text, raw_path, "
        "received_at, imported_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            resume_id, kind, parsed.message_id, parsed.subject, parsed.sender_email,
            parsed.body_text, str(raw_file), parsed.received_at, imported_by,
        ),
    )


def _mark_processed(
    conn: sqlite3.Connection,
    message_id: str,
    kind: str,
    resume_id: int,
    via: str,
    imported_by: Optional[int],
) -> None:
    conn.execute(
        "INSERT INTO processed_messages (message_id, kind, resume_id, via, imported_by) "
        "VALUES (?, ?, ?, ?, ?)",
        (message_id, kind, resume_id, via, imported_by),
    )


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
            outcome, detail = ingest_eml(conn, raw, imported_by=user_id, via="匯入")
            conn.commit()
            summary.results.append(FileResult(name, outcome, detail))
        except EmlError as exc:
            conn.rollback()
            summary.results.append(FileResult(name, UNREADABLE, str(exc)))
        except sqlite3.Error:
            conn.rollback()
            logger.exception("匯入信件寫入失敗")
            summary.results.append(FileResult(name, UNREADABLE, "寫入資料庫失敗"))
    return summary
