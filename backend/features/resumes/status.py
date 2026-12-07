# 履歷狀態變更共用函式（阿崴提供；欣芮、阿圭呼叫）
#
# 狀態流程（與 schema.sql 的 resume_status_guard 觸發器一致）：
#   待篩選     → 已轉寄主管（只能經轉寄）、未錄取
#   已轉寄主管 → 面試中、未錄取
#   面試中     → 已錄取、未錄取
#   已錄取、未錄取：結案，不能再變更
#
# 使用方式：
#   from backend.features.resumes.status import change_status, mark_forwarded, StatusChangeError
#
#   阿圭（轉寄成功後）：
#       new_status = mark_forwarded(conn, resume_id, operator_id=user.id)
#       只有目前是「待篩選」才會改成「已轉寄主管」，其他狀態不變（第 10 節 #3 建議），回傳轉寄後的狀態。
#
#   HR 手動變更（P04 下拉、P03 批次）：
#       change_status(conn, resume_id, "面試中", operator_id=user.id)
#
#   欣芮（還原）：不需要呼叫本檔。封存不改 status，還原時只要清掉 archived_at／archive_reason／archived_by，
#   並同時 SET updated_by = 操作人，觸發器就會寫入「還原」紀錄，狀態自然回到封存前。
#
# 注意：
#   - 這些函式不 commit，由呼叫端決定交易範圍（例如轉寄紀錄與狀態變更要一起成功或一起失敗）。
#   - 權限（角色、資料範圍）不在這裡檢查，由各自的 API 先檢查；這裡只管狀態規則。
#   - 狀態紀錄（status_history）由資料庫觸發器寫入，操作人取自 updated_by；operator_id=None 代表「系統」。
from __future__ import annotations

import sqlite3

FORWARDED = "已轉寄主管"

NEXT_STATUSES: dict[str, tuple[str, ...]] = {
    "待篩選": (FORWARDED, "未錄取"),
    FORWARDED: ("面試中", "未錄取"),
    "面試中": ("已錄取", "未錄取"),
    "已錄取": (),
    "未錄取": (),
}


class StatusChangeError(Exception):
    """狀態不能變更。http_status 供 API 直接回傳；code 與 message 對應前端的 ApiError。"""

    def __init__(self, http_status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.http_status = http_status
        self.code = code
        self.message = message


def manual_next_statuses(current: str) -> list[str]:
    """HR 手動可選的下一個狀態（不含「已轉寄主管」，那只能經轉寄產生）。結案狀態回空清單。"""
    return [s for s in NEXT_STATUSES.get(current, ()) if s != FORWARDED]


def _load(conn: sqlite3.Connection, resume_id: int) -> sqlite3.Row:
    row = conn.execute(
        "SELECT id, status, archived_at FROM resumes WHERE id = ?", (resume_id,)
    ).fetchone()
    if row is None:
        raise StatusChangeError(404, "NOT_FOUND", "找不到這份履歷")
    return row


def _apply(conn: sqlite3.Connection, row: sqlite3.Row, new_status: str, operator_id: int | None) -> None:
    if row["archived_at"] is not None:
        raise StatusChangeError(409, "ARCHIVED", "已封存的履歷不可變更狀態，請先還原")
    current = row["status"]
    if new_status not in NEXT_STATUSES.get(current, ()):
        raise StatusChangeError(400, "INVALID_TRANSITION", f"「{current}」不能變更為「{new_status}」")
    # 帶上目前狀態當條件：同時有人改過時不會蓋掉對方的結果
    cur = conn.execute(
        "UPDATE resumes SET status = ?, updated_by = ? WHERE id = ? AND status = ? AND archived_at IS NULL",
        (new_status, operator_id, row["id"], current),
    )
    if cur.rowcount != 1:
        raise StatusChangeError(409, "CONFLICT", "這份履歷剛被其他人變更，請重新整理後再試")


def change_status(
    conn: sqlite3.Connection, resume_id: int, new_status: str, operator_id: int | None
) -> str:
    """HR 手動變更狀態。不合法時拋出 StatusChangeError；成功回傳新狀態。不 commit。"""
    if new_status == FORWARDED:
        raise StatusChangeError(400, "FORWARD_ONLY", "「已轉寄主管」只能經由轉寄產生")
    if new_status not in NEXT_STATUSES:
        raise StatusChangeError(400, "INVALID_STATUS", "狀態不正確")
    _apply(conn, _load(conn, resume_id), new_status, operator_id)
    return new_status


def mark_forwarded(conn: sqlite3.Connection, resume_id: int, operator_id: int | None) -> str:
    """轉寄成功後呼叫。只有「待篩選」會改成「已轉寄主管」，其他狀態不變。回傳轉寄後的狀態。不 commit。

    已封存的履歷拋出 StatusChangeError（轉寄前應先擋下）。
    """
    row = _load(conn, resume_id)
    if row["archived_at"] is not None:
        raise StatusChangeError(409, "ARCHIVED", "已封存的履歷不可轉寄，請先還原")
    if row["status"] != "待篩選":
        return str(row["status"])
    _apply(conn, row, FORWARDED, operator_id)
    return FORWARDED
