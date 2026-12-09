# P04 履歷詳情的查詢與寫入（SQL 集中在這裡）
from __future__ import annotations

import html
import re
import sqlite3
from pathlib import Path

from backend import db

from .current_user import CurrentUser
from .repo import _to_iso, resume_access
from .status import manual_next_statuses

NOTE_MAX_LENGTH = 500

# 詳情回傳的履歷欄位（不含性別、年齡、國籍等不得顯示的個資，見 CLAUDE.md 規則 5）
RESUME_FIELDS = (
    "id", "job_id", "status", "completeness", "parse_failed", "needs_manual_fill", "duplicate_of",
    "received_at", "source", "platform_title", "applied_at", "platform_code", "referrer",
    "name", "english_name", "email", "phone", "residence", "employment_status",
    "work_type", "expected_salary", "available_date", "desired_location", "available_shifts", "contact_time",
    "school", "major", "degree", "graduation_year", "other_education",
    "experience_range", "certificates", "driving_license", "links",
    "cover_letter", "autobiography",
    "archived_at", "archive_reason",
)
TIME_FIELDS = ("received_at", "applied_at", "archived_at")
BOOL_FIELDS = ("parse_failed", "needs_manual_fill")


def html_to_text(body_html: str) -> str:
    """把 HTML 信件轉成純文字顯示：去掉 script／style 與所有標籤，不保留任何連結或外部資源。"""
    text = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", "", body_html)
    text = re.sub(r"(?i)</t[dh]>\s*(?=<t[dh]\b)", "　", text)
    text = re.sub(r"(?i)<br\s*/?>|</(p|div|li|tr|h[1-6])>", "\n", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _email_body(row: sqlite3.Row) -> str:
    body_text = row["body_text"] or ""
    normalized = re.sub(r"\s+", "", body_text).rstrip("。.")
    html_notice = normalized == "請使用支援HTML的郵件軟體檢視本信件"
    if row["body_html"] and (not normalized or html_notice):
        return html_to_text(str(row["body_html"]))
    return body_text


def get_detail(conn: sqlite3.Connection, user: CurrentUser, resume_id: int) -> dict[str, object]:
    """詳情內容。呼叫前須先以 resume_access 確認為 'ok'。"""
    editable = user.role in ("admin", "recruiter")
    r = conn.execute(
        f"SELECT {', '.join('r.' + f for f in RESUME_FIELDS)}, COALESCE(j.title, '待指派') AS job_title, "
        "u.name AS recruiter FROM resumes r LEFT JOIN jobs j ON j.id = r.job_id "
        "LEFT JOIN users u ON u.id = j.recruiter_id WHERE r.id = ?",
        (resume_id,),
    ).fetchone()
    resume: dict[str, object] = {key: r[key] for key in r.keys()}
    for key in TIME_FIELDS:
        resume[key] = _to_iso(r[key])
    for key in BOOL_FIELDS:
        resume[key] = bool(r[key])
    archived = r["archived_at"] is not None

    duplicate_of = r["duplicate_of"]
    duplicate_accessible = (
        duplicate_of is not None and resume_access(conn, user, int(duplicate_of)) == "ok"
    )

    work = [
        dict(w)
        for w in conn.execute(
            "SELECT company, title, start_month, end_month, is_current, industry, company_size, description"
            " FROM work_experiences WHERE resume_id = ? ORDER BY is_current DESC, start_month DESC, id",
            (resume_id,),
        )
    ]
    for w in work:
        w["is_current"] = bool(w["is_current"])
    skills = [
        row[0]
        for row in conn.execute(
            "SELECT skill FROM resume_skills WHERE resume_id = ? ORDER BY rowid", (resume_id,)
        )
    ]
    languages = [
        dict(row)
        for row in conn.execute(
            "SELECT language, listening, speaking, reading, writing FROM resume_languages WHERE resume_id = ?",
            (resume_id,),
        )
    ]

    emails = [
        {
            "id": e["id"],
            "kind": e["kind"],
            "subject": e["subject"],
            "sender": e["sender"],
            "received_at": _to_iso(e["received_at"]),
            "body": _email_body(e),
            "is_read": bool(e["is_read"]),
        }
        for e in conn.execute(
            "SELECT id, kind, subject, sender, body_text, body_html, received_at, is_read FROM emails"
            " WHERE resume_id = ? ORDER BY kind = '追問', received_at, id",
            (resume_id,),
        )
    ]
    attachments = [
        dict(a)
        for a in conn.execute(
            "SELECT a.id, a.file_name, a.mime_type, a.file_size FROM attachments a"
            " JOIN emails e ON e.id = a.email_id WHERE e.resume_id = ? ORDER BY e.received_at, a.id",
            (resume_id,),
        )
    ]

    history = [
        {
            "event": h["event"],
            "operator": h["operator"],  # None = 系統
            "old_status": h["old_status"],
            "new_status": h["new_status"],
            "note": h["note"],
            "changed_at": _to_iso(h["changed_at"]),
        }
        for h in conn.execute(
            "SELECT h.event, u.name AS operator, h.old_status, h.new_status, h.note, h.changed_at"
            " FROM status_history h LEFT JOIN users u ON u.id = h.operator_id"
            " WHERE h.resume_id = ? ORDER BY h.changed_at DESC, h.id DESC",
            (resume_id,),
        )
    ]

    # 用人主管只看到轉寄給自己的列
    forward_filter, forward_params = ("", []) if editable else (" AND f.recipient_id = ?", [user.id])
    forwards = [
        {
            "sent_at": _to_iso(f["sent_at"]),
            "recipient": f["recipient"],
            "result": f["result"],
            "error_message": f["error_message"],
            "sender": f["sender"],
        }
        for f in conn.execute(
            "SELECT f.sent_at, ru.name AS recipient, f.result, f.error_message, su.name AS sender"
            " FROM forwards f JOIN users ru ON ru.id = f.recipient_id JOIN users su ON su.id = f.sender_id"
            f" WHERE f.resume_id = ?{forward_filter} ORDER BY f.sent_at DESC, f.id DESC",
            [resume_id, *forward_params],
        )
    ]

    # 備註是 HR 內部紀錄：用人主管整塊不回傳（待確認事項 #5 的建議）
    notes = list_notes(conn, resume_id) if editable else None

    return {
        "resume": resume,
        "duplicate_accessible": duplicate_accessible,
        "work_experiences": work,
        "skills": skills,
        "languages": languages,
        "emails": emails,
        "attachments": attachments,
        "status_history": history,
        "forwards": forwards,
        "notes": notes,
        "can_edit": editable,
        "next_statuses": manual_next_statuses(str(r["status"])) if editable and not archived else [],
    }


def mark_resume_read(conn: sqlite3.Connection, resume_id: int) -> None:
    """開啟詳情即標為已讀（schema v2：已讀為全體共用）。不 commit。"""
    conn.execute("UPDATE resumes SET is_read = 1 WHERE id = ? AND is_read = 0", (resume_id,))


def mark_emails_read(conn: sqlite3.Connection, resume_id: int) -> None:
    """切到「原始信件」分頁時，這份履歷的信件（含追問）都標為已讀。不 commit。"""
    conn.execute("UPDATE emails SET is_read = 1 WHERE resume_id = ? AND is_read = 0", (resume_id,))


def list_notes(conn: sqlite3.Connection, resume_id: int) -> list[dict[str, object]]:
    return [
        {"id": n["id"], "content": n["content"], "author": n["author"], "created_at": _to_iso(n["created_at"])}
        for n in conn.execute(
            "SELECT n.id, n.content, u.name AS author, n.created_at FROM notes n"
            " JOIN users u ON u.id = n.author_id WHERE n.resume_id = ? ORDER BY n.created_at DESC, n.id DESC",
            (resume_id,),
        )
    ]


def add_note(conn: sqlite3.Connection, resume_id: int, author_id: int, content: str) -> dict[str, object]:
    """新增備註（內容須已去前後空白、1–500 字）。不 commit。"""
    cur = conn.execute(
        "INSERT INTO notes (resume_id, author_id, content) VALUES (?, ?, ?)", (resume_id, author_id, content)
    )
    n = conn.execute(
        "SELECT n.id, n.content, u.name AS author, n.created_at FROM notes n JOIN users u ON u.id = n.author_id"
        " WHERE n.id = ?",
        (cur.lastrowid,),
    ).fetchone()
    return {"id": n["id"], "content": n["content"], "author": n["author"], "created_at": _to_iso(n["created_at"])}


def find_attachment(conn: sqlite3.Connection, resume_id: int, attachment_id: int) -> sqlite3.Row | None:
    """附件必須屬於這份履歷的信件。"""
    return conn.execute(
        "SELECT a.id, a.file_name, a.file_path, a.mime_type FROM attachments a"
        " JOIN emails e ON e.id = a.email_id WHERE a.id = ? AND e.resume_id = ?",
        (attachment_id, resume_id),
    ).fetchone()


def attachment_file(file_path: str) -> Path | None:
    """附件存放路徑一律在 data/ 底下（相對於 data/，或位於 data/ 內的絕對路徑）；其他位置一律拒絕。"""
    data_dir = (db.ROOT / "data").resolve()
    path = Path(file_path)
    resolved = (path if path.is_absolute() else data_dir / path).resolve()
    if not resolved.is_relative_to(data_dir) or not resolved.is_file():
        return None
    return resolved
