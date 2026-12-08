# 封存與還原（欣芮，US-12、US-13）
#
# 「封存」是獨立旗標 archived_at，不改 status。封存時寫入原因與操作人；還原時三個欄位清空，
# 並同時 SET updated_by，觸發器就會寫入「還原」紀錄。封存與還原的狀態歷程由資料庫觸發器寫入。
#
# 注意：
#   - 這些函式不 commit，由呼叫端決定交易範圍。
#   - 權限（角色、資料範圍）不在這裡檢查，由 router 先檢查。
#   - 錯誤沿用 status.StatusChangeError，router 統一轉成 {"code","message"}。
from __future__ import annotations

import sqlite3

from backend.core import clock

from .status import StatusChangeError

# 與 schema.sql 的 archive_reason CHECK 一致
ARCHIVE_REASONS: tuple[str, ...] = ("不符資格", "已錄取", "已婉拒", "重複投遞", "非應徵信", "其他")


def _load(conn: sqlite3.Connection, resume_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT id, archived_at FROM resumes WHERE id = ?", (resume_id,)).fetchone()
    if row is None:
        raise StatusChangeError(404, "NOT_FOUND", "找不到這份履歷")
    return row


def archive_resume(conn: sqlite3.Connection, resume_id: int, reason: str, operator_id: int) -> None:
    """封存一份履歷。原因必須在 ARCHIVE_REASONS 內；已封存回 409。"""
    if reason not in ARCHIVE_REASONS:
        raise StatusChangeError(400, "INVALID_REASON", "封存原因不正確")
    row = _load(conn, resume_id)
    if row["archived_at"] is not None:
        raise StatusChangeError(409, "ALREADY_ARCHIVED", "這份履歷已封存")
    cur = conn.execute(
        "UPDATE resumes SET archived_at = ?, archive_reason = ?, archived_by = ?, updated_by = ? "
        "WHERE id = ? AND archived_at IS NULL",
        (clock.now_str(), reason, operator_id, operator_id, resume_id),
    )
    if cur.rowcount != 1:
        raise StatusChangeError(409, "CONFLICT", "這份履歷剛被其他人變更，請重新整理後再試")


def restore_resume(conn: sqlite3.Connection, resume_id: int, operator_id: int) -> None:
    """還原已封存的履歷。狀態不變，回到封存前的狀態；未封存回 409。"""
    row = _load(conn, resume_id)
    if row["archived_at"] is None:
        raise StatusChangeError(409, "NOT_ARCHIVED", "這份履歷未封存")
    cur = conn.execute(
        "UPDATE resumes SET archived_at = NULL, archive_reason = NULL, archived_by = NULL, updated_by = ? "
        "WHERE id = ? AND archived_at IS NOT NULL",
        (operator_id, resume_id),
    )
    if cur.rowcount != 1:
        raise StatusChangeError(409, "CONFLICT", "這份履歷剛被其他人變更，請重新整理後再試")
