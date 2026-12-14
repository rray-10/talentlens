# 流程、結案、還原、人工審核（改版後的履歷狀態規則，見 ARCHITECTURE.md 第 9 節與 migration 0011）
#
# 規則：
#   - 只有符合的履歷才有流程階段；不符合或待確認者不進入流程。
#   - 三個開放階段（待聯繫、已聯繫、已安排面試）可任意往返；往回需要備註。
#   - 錄取、未錄取是結果：設定時同時結案（結案原因＝已錄取／未錄取），並保存結案前的配對結果與流程階段。
#   - 結案後不可改流程；還原會寫回結案前保存的配對結果與流程階段。
#   - 人工審核只用於待確認的履歷：寫入判定，符合者進入「待聯繫」。
#
# 注意：
#   - 這些函式不 commit，由 router 決定交易範圍；權限與資料範圍由 router 先檢查。
#   - 歷程寫入 status_history（手動），存取紀錄由 router 呼叫 log_access。
from __future__ import annotations

import sqlite3

from backend.core import clock

OPEN_STAGES = ("待聯繫", "已聯繫", "已安排面試")
TERMINAL_STAGES = ("錄取", "未錄取")
STAGE_ORDER = {s: i for i, s in enumerate(OPEN_STAGES)}
# 結案原因：「已錄取」「未錄取」只由流程的錄取、未錄取產生；「已轉介」由轉介產生
# 「未錄取」只由流程的未錄取產生（不能手動結案），避免結案原因與目前階段矛盾
MANUAL_CLOSE_REASONS = ("不符資格", "未回覆", "求職者婉拒", "非應徵信", "其他")
TERMINAL_CLOSE_REASON = {"錄取": "已錄取", "未錄取": "未錄取"}
VERDICTS = ("符合", "不符合")


class FlowError(Exception):
    """流程規則不符。http_status 供 API 直接回傳；code 與 message 對應前端的 ApiError。"""

    def __init__(self, http_status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.http_status = http_status
        self.code = code
        self.message = message


def _load(conn: sqlite3.Connection, resume_id: int) -> sqlite3.Row:
    row = conn.execute(
        "SELECT id, match_result, stage, closed_at FROM resumes WHERE id = ?", (resume_id,)
    ).fetchone()
    if row is None:
        raise FlowError(404, "NOT_FOUND", "找不到這份履歷")
    return row


def _now() -> str:
    return clock.now_str()


def change_stage(
    conn: sqlite3.Connection,
    resume_id: int,
    new_stage: str,
    operator_id: int,
    note: str | None = None,
) -> dict[str, object]:
    """改變流程階段。錄取、未錄取會同時結案。回傳變更後的 match_result、stage、closed。"""
    if new_stage not in OPEN_STAGES + TERMINAL_STAGES:
        raise FlowError(400, "INVALID_STAGE", "流程階段不正確")
    row = _load(conn, resume_id)
    if row["closed_at"] is not None:
        raise FlowError(409, "RESUME_CLOSED", "這份履歷已結案，請先還原再變更流程")
    if row["match_result"] != "符合":
        raise FlowError(400, "NOT_IN_FLOW", "只有符合的履歷才能進入流程")
    old = row["stage"]
    if old is None:
        if new_stage != "待聯繫":
            raise FlowError(400, "INVALID_TRANSITION", "尚未進入流程，只能先設為待聯繫")
    elif new_stage == old:
        raise FlowError(400, "SAME_STAGE", "流程階段沒有改變")
    elif old in STAGE_ORDER and new_stage in STAGE_ORDER and STAGE_ORDER[new_stage] < STAGE_ORDER[old]:
        if not (note and note.strip()):
            raise FlowError(400, "NOTE_REQUIRED", "往回移動流程需要填寫原因")

    terminal = new_stage in TERMINAL_STAGES
    now = _now()
    if terminal:
        conn.execute(
            "UPDATE resumes SET stage = ?, closed_at = ?, close_reason = ?, closed_by = ?, updated_by = ?,"
            " pre_close_match_result = match_result, pre_close_stage = ? WHERE id = ? AND closed_at IS NULL",
            (new_stage, now, TERMINAL_CLOSE_REASON[new_stage], operator_id, operator_id, old, resume_id),
        )
    else:
        conn.execute(
            "UPDATE resumes SET stage = ?, updated_by = ? WHERE id = ? AND closed_at IS NULL",
            (new_stage, operator_id, resume_id),
        )
    conn.execute(
        "INSERT INTO status_history (resume_id, event, source, operator_id, old_value, new_value, note, changed_at)"
        " VALUES (?, '流程變更', '手動', ?, ?, ?, ?, ?)",
        (resume_id, operator_id, old, new_stage, (note or "").strip() or None, now),
    )
    if terminal:
        conn.execute(
            "INSERT INTO status_history (resume_id, event, source, operator_id, new_value, note, changed_at)"
            " VALUES (?, '結案', '手動', ?, ?, ?, ?)",
            (resume_id, operator_id, TERMINAL_CLOSE_REASON[new_stage], "流程結果", now),
        )
    return _summary(conn, resume_id)


def close_resume(
    conn: sqlite3.Connection,
    resume_id: int,
    reason: str,
    operator_id: int,
    note: str | None = None,
) -> dict[str, object]:
    """結案（獨立旗標）。保存結案前的配對結果與流程階段；不改變兩者。"""
    if reason not in MANUAL_CLOSE_REASONS:
        raise FlowError(400, "INVALID_REASON", "結案原因不正確")
    row = _load(conn, resume_id)
    if row["closed_at"] is not None:
        raise FlowError(409, "ALREADY_CLOSED", "這份履歷已結案")
    now = _now()
    conn.execute(
        "UPDATE resumes SET closed_at = ?, close_reason = ?, closed_by = ?, updated_by = ?,"
        " pre_close_match_result = match_result, pre_close_stage = stage WHERE id = ? AND closed_at IS NULL",
        (now, reason, operator_id, operator_id, resume_id),
    )
    conn.execute(
        "INSERT INTO status_history (resume_id, event, source, operator_id, new_value, note, changed_at)"
        " VALUES (?, '結案', '手動', ?, ?, ?, ?)",
        (resume_id, operator_id, reason, (note or "").strip() or None, now),
    )
    return _summary(conn, resume_id)


def restore_resume(conn: sqlite3.Connection, resume_id: int, operator_id: int) -> dict[str, object]:
    """還原：只寫回結案前保存的配對結果與流程階段，並清除結案欄位。"""
    row = conn.execute(
        "SELECT id, closed_at, close_reason, pre_close_match_result, pre_close_stage FROM resumes WHERE id = ?",
        (resume_id,),
    ).fetchone()
    if row is None:
        raise FlowError(404, "NOT_FOUND", "找不到這份履歷")
    if row["closed_at"] is None:
        raise FlowError(409, "NOT_CLOSED", "這份履歷未結案")
    now = _now()
    conn.execute(
        "UPDATE resumes SET match_result = pre_close_match_result, stage = pre_close_stage,"
        " closed_at = NULL, close_reason = NULL, closed_by = NULL,"
        " pre_close_match_result = NULL, pre_close_stage = NULL, updated_by = ?"
        " WHERE id = ? AND closed_at IS NOT NULL",
        (operator_id, resume_id),
    )
    conn.execute(
        "INSERT INTO status_history (resume_id, event, source, operator_id, old_value, new_value, changed_at)"
        " VALUES (?, '還原', '手動', ?, ?, ?, ?)",
        (resume_id, operator_id, row["close_reason"], row["pre_close_stage"], now),
    )
    return _summary(conn, resume_id)


def review_match(
    conn: sqlite3.Connection,
    resume_id: int,
    verdict: str,
    reason: str,
    operator_id: int,
) -> dict[str, object]:
    """人工審核：待確認 → 符合（進入「待聯繫」）或不符合。理由必填，寫入判定紀錄。"""
    if verdict not in VERDICTS:
        raise FlowError(400, "INVALID_VERDICT", "審核結果不正確")
    if not reason.strip():
        raise FlowError(400, "REASON_REQUIRED", "請填寫判定理由")
    row = _load(conn, resume_id)
    if row["closed_at"] is not None:
        raise FlowError(409, "RESUME_CLOSED", "這份履歷已結案，請先還原")
    if row["match_result"] != "待確認":
        raise FlowError(409, "NOT_PENDING", "只有待確認的履歷需要人工審核")
    now = _now()
    stage = "待聯繫" if verdict == "符合" else None
    conn.execute(
        "UPDATE resumes SET match_result = ?, stage = ?, updated_by = ? WHERE id = ?",
        (verdict, stage, operator_id, resume_id),
    )
    # 尚未判定的條件一併記為人工審核結果
    conn.execute(
        "UPDATE resume_match_results SET verdict = ?, reason = ?, is_manual = 1, reviewed_by = ?, reviewed_at = ?"
        " WHERE resume_id = ? AND verdict = '待確認'",
        (verdict, reason.strip(), operator_id, now, resume_id),
    )
    conn.execute(
        "INSERT INTO status_history (resume_id, event, source, operator_id, old_value, new_value, note, changed_at)"
        " VALUES (?, '人工審核', '手動', ?, '待確認', ?, ?, ?)",
        (resume_id, operator_id, verdict, reason.strip(), now),
    )
    return _summary(conn, resume_id)


def _summary(conn: sqlite3.Connection, resume_id: int) -> dict[str, object]:
    row = conn.execute(
        "SELECT id, match_result, stage, closed_at, close_reason FROM resumes WHERE id = ?", (resume_id,)
    ).fetchone()
    return {
        "id": row["id"],
        "match_result": row["match_result"],
        "stage": row["stage"],
        "closed": row["closed_at"] is not None,
        "close_reason": row["close_reason"],
    }
