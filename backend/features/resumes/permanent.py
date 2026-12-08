# 永久刪除（欣芮，P05，僅系統管理員）
#
# 只能刪除已封存的履歷。資料列由 ON DELETE CASCADE 連帶刪除信件、附件、備註與歷程；
# 磁碟上的 .eml 與附件檔案資料庫刪不到，必須另外刪（ARCHITECTURE.md 第 19 節）。
#
# 順序：先在交易內刪列並寫入存取紀錄，commit 之後才刪檔案。
# 若檔案刪除失敗，資料已不可見，只會留下孤兒檔案，記在日誌中，不會回滾資料庫。
from __future__ import annotations

import logging
import sqlite3
from pathlib import Path

from backend import db

from .status import StatusChangeError

logger = logging.getLogger(__name__)


def collect_files(conn: sqlite3.Connection, resume_id: int) -> list[str]:
    """這份履歷的 .eml 與附件路徑（刪列前取得，刪除後就查不到了）。"""
    rows = conn.execute(
        "SELECT raw_path AS path FROM emails WHERE resume_id = ? AND raw_path IS NOT NULL "
        "UNION ALL "
        "SELECT a.file_path AS path FROM attachments a JOIN emails e ON e.id = a.email_id "
        "WHERE e.resume_id = ?",
        (resume_id, resume_id),
    ).fetchall()
    return [str(r["path"]) for r in rows]


def delete_resume(conn: sqlite3.Connection, resume_id: int, operator_id: int) -> list[str]:
    """刪除已封存的履歷列。未封存拋出 409。回傳要事後刪除的檔案路徑。不 commit。"""
    row = conn.execute("SELECT archived_at FROM resumes WHERE id = ?", (resume_id,)).fetchone()
    if row is None:
        raise StatusChangeError(404, "NOT_FOUND", "找不到這份履歷")
    if row["archived_at"] is None:
        raise StatusChangeError(409, "NOT_ARCHIVED", "請先封存，才能永久刪除")
    paths = collect_files(conn, resume_id)
    conn.execute("DELETE FROM resumes WHERE id = ? AND archived_at IS NOT NULL", (resume_id,))
    return paths


def remove_files(paths: list[str]) -> int:
    """刪除檔案。只刪 data/ 底下的檔案（與附件下載的路徑規則相同）；已不存在的檔案略過。回傳失敗筆數。"""
    data_dir = (db.ROOT / "data").resolve()
    failed = 0
    for path in paths:
        candidate = Path(path)
        resolved = (candidate if candidate.is_absolute() else data_dir / candidate).resolve()
        if not resolved.is_relative_to(data_dir):
            logger.warning("永久刪除時略過 data/ 以外的檔案路徑：%s", path)
            failed += 1
            continue
        if not resolved.is_file():
            continue
        try:
            resolved.unlink()
        except OSError:
            logger.exception("永久刪除時無法刪除檔案：%s", path)
            failed += 1
    return failed
