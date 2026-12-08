"""轉寄服務。

規則（依 FEATURE_SPEC 與 ARCHITECTURE）：
- 只有系統管理員，或負責該職缺的招募專員可以轉寄；用人主管不可。
- 已封存的履歷不可轉寄（要先還原）。
- 收件人只能是啟用中的用人主管。
- 每位收件人各寫一筆 forwards 紀錄（成功或失敗）。
- 只要有一位成功，且履歷目前是「待篩選」，就改為「已轉寄主管」；其他狀態只記紀錄。
- 失敗的收件人可以單獨重試，重試會新增一筆紀錄，不覆蓋舊紀錄。

注意：資料表結構不變，所有寫入都用既有欄位（schema.sql）。
"""

from __future__ import annotations  # 讓 str | None 這類寫法在 Python 3.9 也能執行

import sqlite3
import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from ..common.errors import AppError, Conflict, Forbidden, InvalidInput, NotFound
from .mailer import Mailer, MailError

# 轉寄相關錯誤統一用 AppError 的子類（可帶 HTTP 狀態碼）；保留舊名稱方便測試與既有程式
ForwardError = AppError


@dataclass(frozen=True)
class RecipientResult:
    recipient_id: int
    email: str
    ok: bool
    error: str | None


@dataclass(frozen=True)
class ForwardOutcome:
    batch_id: str
    results: list[RecipientResult]
    status_changed: bool


def _load_resume(conn: sqlite3.Connection, resume_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM resumes WHERE id = ?", (resume_id,)).fetchone()
    if row is None:
        raise NotFound("找不到此履歷")
    if row["archived_at"] is not None:
        raise Conflict("已封存的履歷不能轉寄，請先還原")
    return row


def _check_sender(conn: sqlite3.Connection, sender_id: int, resume: sqlite3.Row) -> None:
    user = conn.execute(
        "SELECT id, role, is_active FROM users WHERE id = ?", (sender_id,)
    ).fetchone()
    if user is None or not user["is_active"]:
        raise Forbidden("操作者不存在或已停用")
    if user["role"] == "admin":
        return
    if user["role"] == "recruiter":
        job = conn.execute(
            "SELECT recruiter_id FROM jobs WHERE id = ?", (resume["job_id"],)
        ).fetchone()
        # 未分類履歷（job_id 為空）沒有負責人，招募專員看不到，也不能轉寄
        if job is not None and job["recruiter_id"] == sender_id:
            return
        raise Forbidden("只能轉寄自己負責職缺的履歷")
    raise Forbidden("用人主管不能轉寄履歷")


def _load_recipient(conn: sqlite3.Connection, recipient_id: int) -> sqlite3.Row:
    row = conn.execute(
        "SELECT id, email, role, is_active FROM users WHERE id = ?", (recipient_id,)
    ).fetchone()
    if row is None or row["role"] != "manager" or not row["is_active"]:
        raise InvalidInput("收件人必須是啟用中的用人主管")
    return row


def _attachments_of(conn: sqlite3.Connection, resume_id: int) -> list[tuple[str, str]]:
    rows = conn.execute(
        """SELECT a.file_name, a.file_path
           FROM attachments a JOIN emails e ON e.id = a.email_id
           WHERE e.resume_id = ? AND e.kind = '應徵'""",
        (resume_id,),
    ).fetchall()
    return [(r["file_name"], r["file_path"]) for r in rows]


def _insert_forward(
    conn: sqlite3.Connection,
    *,
    batch_id: str,
    resume_id: int,
    sender_id: int,
    recipient_id: int,
    subject: str,
    body: str,
    include_attachment: bool,
    ok: bool,
    error: str | None,
) -> None:
    conn.execute(
        """INSERT INTO forwards
           (batch_id, resume_id, sender_id, recipient_id, subject, body,
            include_attachment, result, error_message)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            batch_id,
            resume_id,
            sender_id,
            recipient_id,
            subject,
            body,
            1 if include_attachment else 0,
            "成功" if ok else "失敗",
            None if ok else error,
        ),
    )


def _send_one(
    mailer: Mailer,
    recipient: sqlite3.Row,
    subject: str,
    body: str,
    attachments: Sequence[tuple[str, str]],
) -> tuple[bool, str | None]:
    try:
        mailer.send(to=recipient["email"], subject=subject, body=body, attachments=attachments)
        return True, None
    except MailError as exc:
        return False, str(exc) or "寄送失敗"


def _mark_forwarded_if_eligible(
    conn: sqlite3.Connection, resume: sqlite3.Row, sender_id: int, any_ok: bool
) -> bool:
    if any_ok and resume["status"] == "待篩選":
        conn.execute(
            "UPDATE resumes SET status = '已轉寄主管', updated_by = ? WHERE id = ?",
            (sender_id, resume["id"]),
        )
        return True
    return False


def forward_resume(
    conn: sqlite3.Connection,
    *,
    resume_id: int,
    sender_id: int,
    recipient_ids: Sequence[int],
    subject: str,
    body: str,
    include_attachment: bool,
    mailer: Mailer,
) -> ForwardOutcome:
    """把一份履歷寄給一位或多位用人主管。每位收件人各寫一筆紀錄。"""
    resume = _load_resume(conn, resume_id)
    _check_sender(conn, sender_id, resume)

    unique_ids = list(dict.fromkeys(recipient_ids))
    if not unique_ids:
        raise InvalidInput("請至少選擇一位收件人")
    recipients = [_load_recipient(conn, rid) for rid in unique_ids]

    if not subject.strip():
        raise InvalidInput("主旨不可空白")

    attachments = _attachments_of(conn, resume_id) if include_attachment else []
    batch_id = str(uuid.uuid4())
    results: list[RecipientResult] = []
    for recipient in recipients:
        ok, error = _send_one(mailer, recipient, subject, body, attachments)
        _insert_forward(
            conn,
            batch_id=batch_id,
            resume_id=resume_id,
            sender_id=sender_id,
            recipient_id=recipient["id"],
            subject=subject,
            body=body,
            include_attachment=include_attachment,
            ok=ok,
            error=error,
        )
        results.append(RecipientResult(recipient["id"], recipient["email"], ok, error))

    changed = _mark_forwarded_if_eligible(conn, resume, sender_id, any(r.ok for r in results))
    conn.commit()
    return ForwardOutcome(batch_id=batch_id, results=results, status_changed=changed)


def retry_recipient(
    conn: sqlite3.Connection,
    *,
    resume_id: int,
    sender_id: int,
    recipient_id: int,
    mailer: Mailer,
) -> RecipientResult:
    """重寄給上一次失敗的收件人。沿用上次的主旨、內文與附件設定，新增一筆紀錄。"""
    last = conn.execute(
        """SELECT subject, body, include_attachment FROM forwards
           WHERE resume_id = ? AND recipient_id = ? AND result = '失敗'
           ORDER BY id DESC LIMIT 1""",
        (resume_id, recipient_id),
    ).fetchone()
    if last is None:
        raise NotFound("沒有可重試的失敗紀錄")

    resume = _load_resume(conn, resume_id)
    _check_sender(conn, sender_id, resume)
    recipient = _load_recipient(conn, recipient_id)

    include = bool(last["include_attachment"])
    attachments = _attachments_of(conn, resume_id) if include else []
    ok, error = _send_one(mailer, recipient, last["subject"], last["body"] or "", attachments)
    _insert_forward(
        conn,
        batch_id=str(uuid.uuid4()),
        resume_id=resume_id,
        sender_id=sender_id,
        recipient_id=recipient_id,
        subject=last["subject"],
        body=last["body"] or "",
        include_attachment=include,
        ok=ok,
        error=error,
    )
    _mark_forwarded_if_eligible(conn, resume, sender_id, ok)
    conn.commit()
    return RecipientResult(recipient_id, recipient["email"], ok, error)
