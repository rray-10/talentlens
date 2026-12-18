# P04 履歷詳情的查詢與寫入（SQL 集中在這裡）
from __future__ import annotations

import html
import re
import sqlite3
from pathlib import Path

from backend import db

from .current_user import CurrentUser
from .matching import is_blacklisted
from . import edit as edit_module
from .history_check import history_check
from .repo import _to_iso, resume_access

# 流程階段（與 migration 0011 的 CHECK 一致）：三個開放階段可任意往返；錄取、未錄取會結案
OPEN_STAGES = ("待聯繫", "已聯繫", "已安排面試")
TERMINAL_STAGES = ("錄取", "未錄取")

NOTE_MAX_LENGTH = 500

# 詳情回傳的履歷欄位（不含性別、年齡、國籍等不得顯示的個資，見 CLAUDE.md 規則 5）
RESUME_FIELDS = (
    "id", "job_id", "origin", "referred_from_id",
    "match_result", "stage", "closed_at", "close_reason", "pre_close_match_result", "pre_close_stage",
    "completeness", "parse_failed", "needs_manual_fill",
    "received_at", "source", "platform_title", "applied_at", "platform_code", "referrer",
    "name", "english_name", "email", "phone", "residence", "employment_status",
    "work_type", "expected_salary", "available_date", "desired_location", "available_shifts", "contact_time",
    "school", "major", "degree", "graduation_year", "other_education",
    "experience_range", "experience_min_years", "certificates", "driving_license", "links",
    "cover_letter", "autobiography",
)
TIME_FIELDS = ("received_at", "applied_at", "closed_at")
BOOL_FIELDS = ("parse_failed", "needs_manual_fill")

# 待人工補填的必要欄位：缺少者列在提示中（欄位名稱與介面一致）。工作經歷、技能另外以清單判斷
def missing_fields(resume: dict[str, object]) -> list[str]:
    """履歷完整性（A10）：必要為姓名、最高學歷、應徵職缺（待指派者未完成）；Email 與手機擇一。
    其他欄位不判斷、不影響完整性。完整者才進入職缺配對。"""
    missing = []
    if not resume.get("name"):
        missing.append("姓名")
    if not resume.get("degree"):
        missing.append("最高學歷")
    if resume.get("job_id") is None:
        missing.append("應徵職缺")
    if not resume.get("email") and not resume.get("phone"):
        missing.append("Email 或手機")
    return missing


def _fit_of(conn: sqlite3.Connection, resume_id: int, job_id: int) -> dict[str, int]:
    """已有轉介紀錄的職缺：目前履歷對該職缺的條件符合數（線框「必要 2/2 通過・加分 1/1」）。"""
    from .matching import _facts
    from .referral import job_fit

    return job_fit(conn, _facts(conn, resume_id), job_id)


def allowed_next_stages(stage: str | None, match_result: str, closed: bool) -> list[str]:
    """這份履歷可以改成的流程階段（與資料庫的流程守門一致；結案中不可改）。

    - 不符合或待確認：不進入流程，回傳空。
    - 尚未進入流程（符合但無階段）：只能進入「待聯繫」。
    - 三個開放階段之間可以往返（往回需要備註，由服務層檢查）；錄取、未錄取會同時結案。
    """
    if closed or match_result != "符合":
        return []
    if stage is None:
        return ["待聯繫"]
    return [s for s in OPEN_STAGES if s != stage] + list(TERMINAL_STAGES)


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
        "u.name AS recruiter, j.recruiter_id AS recruiter_id FROM resumes r LEFT JOIN jobs j ON j.id = r.job_id "
        "LEFT JOIN users u ON u.id = j.recruiter_id WHERE r.id = ?",
        (resume_id,),
    ).fetchone()
    resume: dict[str, object] = {key: r[key] for key in r.keys() if key != "recruiter_id"}
    for key in TIME_FIELDS:
        resume[key] = _to_iso(r[key])
    for key in BOOL_FIELDS:
        resume[key] = bool(r[key])
    closed = r["closed_at"] is not None

    # 轉介來源：這份是轉介來的，可跳回原履歷（原履歷對這位使用者可見才提供連結）
    referred_from = None
    if r["referred_from_id"] is not None:
        origin_id = int(r["referred_from_id"])
        origin = conn.execute(
            "SELECT r.id, r.name, r.match_result, r.close_reason, COALESCE(j.title, '待指派') AS job_title"
            " FROM resumes r LEFT JOIN jobs j ON j.id = r.job_id WHERE r.id = ?",
            (origin_id,),
        ).fetchone()
        accessible = origin is not None and resume_access(conn, user, origin_id) == "ok"
        referred_from = {
            "id": origin_id,
            "accessible": accessible,
            "job_title": origin["job_title"] if accessible else None,
            "match_result": origin["match_result"] if accessible else None,
            "close_reason": origin["close_reason"] if accessible else None,
        }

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

    # 條件判定（含引用的履歷段落）；尚未判定的條件不會有列
    match_results = [
        {
            "condition_id": m["condition_id"],
            "type": m["type"],
            "kind": m["kind"],
            "condition": m["raw_text"],
            "verdict": m["verdict"],
            "reason": m["reason"],
            "evidence": m["evidence"],
            "is_manual": bool(m["is_manual"]),
            "reviewed_at": _to_iso(m["reviewed_at"]),
        }
        for m in conn.execute(
            "SELECT m.condition_id, c.type, c.kind, c.raw_text, m.verdict, m.reason, m.evidence, m.is_manual, m.reviewed_at"
            " FROM resume_match_results m JOIN job_conditions c ON c.id = m.condition_id"
            " WHERE m.resume_id = ? ORDER BY c.type = '必要' DESC, c.id",
            (resume_id,),
        )
    ]
    # 黑名單是必要條件，依履歷的 Email／手機即時查詢（不寫入條件判定表），結果顯示在媒合結果的第一列
    if match_results:
        blacklisted = is_blacklisted(conn, resume_id)
        match_results.insert(
            0,
            {
                "condition_id": None,
                "type": "必要",
                "kind": "黑名單",
                "condition": "非黑名單",
                "verdict": "不符合" if blacklisted else "符合",
                "reason": "Email 或手機與黑名單紀錄相符" if blacklisted else "無黑名單紀錄",
                "evidence": None,
                "is_manual": False,
                "reviewed_at": None,
            },
        )
    reminders = [
        {"kind": x["kind"], "detail": x["detail"], "evidence": x["evidence"]}
        for x in conn.execute(
            "SELECT kind, detail, evidence FROM resume_reminders WHERE resume_id = ? ORDER BY id", (resume_id,)
        )
    ]

    # 投遞紀錄：最終版依投遞時間判定（無投遞時間者以收信時間代替）；其他版本只供比對
    deliveries_raw = conn.execute(
        "SELECT d.id, d.email_id, d.platform, d.applied_at, d.received_at"
        " FROM resume_deliveries d WHERE d.resume_id = ?",
        (resume_id,),
    ).fetchall()
    latest_id = max(
        deliveries_raw,
        key=lambda d: (d["applied_at"] or d["received_at"], d["id"]),
        default=None,
    )
    latest_id = latest_id["id"] if latest_id is not None else None
    deliveries = [
        {
            "id": d["id"],
            "email_id": d["email_id"],
            "platform": d["platform"],
            "applied_at": _to_iso(d["applied_at"]),
            "received_at": _to_iso(d["received_at"]),
            "is_latest": d["id"] == latest_id,
        }
        for d in sorted(
            deliveries_raw, key=lambda d: (d["applied_at"] or d["received_at"], d["id"]), reverse=True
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
            "SELECT a.id, a.email_id, a.file_name, a.mime_type, a.file_size FROM attachments a"
            " JOIN emails e ON e.id = a.email_id WHERE e.resume_id = ? ORDER BY e.received_at, a.id",
            (resume_id,),
        )
    ]

    history = [
        {
            "event": h["event"],
            "source": h["source"],
            "operator": h["operator"],  # None = 系統
            "old_value": h["old_value"],
            "new_value": h["new_value"],
            "note": h["note"],
            "changed_at": _to_iso(h["changed_at"]),
        }
        for h in conn.execute(
            "SELECT h.event, h.source, u.name AS operator, h.old_value, h.new_value, h.note, h.changed_at"
            " FROM status_history h LEFT JOIN users u ON u.id = h.operator_id"
            " WHERE h.resume_id = ? ORDER BY h.changed_at DESC, h.id DESC",
            (resume_id,),
        )
    ]

    # 人工編輯併入操作紀錄：來自存取紀錄 resume_edit（只有時間與操作人，不含欄位內容）
    history += [
        {
            "event": "編輯",
            "source": "手動",
            "operator": e["operator"],
            "old_value": None,
            "new_value": None,
            "note": "編輯履歷",
            "changed_at": _to_iso(e["occurred_at"]),
        }
        for e in conn.execute(
            "SELECT a.occurred_at, u.name AS operator FROM access_logs a LEFT JOIN users u ON u.id = a.user_id"
            " WHERE a.action = 'resume_edit' AND a.target_type = 'resume' AND a.target_id = ?",
            (resume_id,),
        )
    ]
    history.sort(key=lambda item: item["changed_at"] or "", reverse=True)

    # 流程時間軸：每個階段最近一次進入的時間與來源（沒有進入過的為 None）
    timeline = []
    for stage in ("待聯繫", "已聯繫", "已安排面試", "錄取", "未錄取"):
        entered = conn.execute(
            "SELECT h.changed_at, h.source FROM status_history h WHERE h.resume_id = ?"
            " AND h.event = '流程變更' AND h.new_value = ? ORDER BY h.changed_at DESC, h.id DESC LIMIT 1",
            (resume_id, stage),
        ).fetchone()
        timeline.append({
            "stage": stage,
            "entered_at": _to_iso(entered["changed_at"]) if entered else None,
            "source": entered["source"] if entered else None,
        })

    # 轉介：這份履歷作為來源的轉介（聯繫紀錄僅人資可見）
    referrals = []
    for ref in conn.execute(
        "SELECT f.id, f.target_job_id, f.status, f.converted_resume_id, f.converted_at, COALESCE(j.title, '未知') AS target_title"
        " FROM referrals f JOIN jobs j ON j.id = f.target_job_id WHERE f.source_resume_id = ? ORDER BY f.id",
        (resume_id,),
    ):
        contacts = []
        if editable:
            contacts = [
                {
                    "channel": c["channel"],
                    "contacted_at": _to_iso(c["contacted_at"]),
                    "result": c["result"],
                    "note": c["note"],
                    "contacted_by": c["contacted_by"],
                }
                for c in conn.execute(
                    "SELECT c.channel, c.contacted_at, c.result, c.note, u.name AS contacted_by"
                    " FROM referral_contacts c JOIN users u ON u.id = c.contacted_by"
                    " WHERE c.referral_id = ? ORDER BY c.contacted_at DESC, c.id DESC",
                    (ref["id"],),
                )
            ]
        referrals.append(
            {
                "id": ref["id"],
                "target_job_id": ref["target_job_id"],
                "target_job": ref["target_title"],
                # 狀態跟著最近一次聯繫的結果；尚未聯繫時為「未回覆」
                "status": ref["status"],
                "converted_resume_id": ref["converted_resume_id"],
                "converted_at": _to_iso(ref["converted_at"]),
                "fit": _fit_of(conn, resume_id, ref["target_job_id"]),
                "contacts": contacts,
            }
        )
    # 可轉介的職缺直接列在轉介區塊：還沒有轉介紀錄者以「未回覆」呈現（id 為 None，第一次操作時才建立）
    # A12：所有未結案的履歷都可轉介（與列表「可轉介」判斷一致），不限配對結果
    if editable and r["closed_at"] is None:
        from .referral import eligible_target_jobs

        recorded = {ref["target_job_id"] for ref in conn.execute(
            "SELECT target_job_id FROM referrals WHERE source_resume_id = ?", (resume_id,)
        )}
        for job in eligible_target_jobs(conn, resume_id):
            if job["id"] in recorded:
                continue
            referrals.append(
                {
                    "id": None,
                    "target_job_id": job["id"],
                    "target_job": job["title"],
                    "status": "未回覆",
                    "converted_resume_id": None,
                    "converted_at": None,
                    "fit": {k: job[k] for k in ("required_pass", "required_total", "preferred_pass", "preferred_total")},
                    "contacts": [],
                }
            )

    # 備註是 HR 內部紀錄：用人主管整塊不回傳
    notes = list_notes(conn, resume_id) if editable else None

    from backend.features.resumes.matching import referrable_ids

    # 配對結果「可轉介」：未結案且有其他開放職缺可以符合（與列表相同的判斷；A12 所有結果都可轉介）
    referrable = not closed and resume_id in referrable_ids(conn, [resume_id])

    job_closed = r["job_id"] is not None and conn.execute(
        "SELECT is_open FROM jobs WHERE id = ?", (r["job_id"],)
    ).fetchone()["is_open"] == 0  # A15：所屬職缺已關閉

    return {
        "resume": resume,
        "job_closed": job_closed,
        "referred_from": referred_from,
        "work_experiences": work,
        "skills": skills,
        "languages": languages,
        "match_results": match_results,
        "reminders": reminders,
        "deliveries": deliveries,
        "emails": emails,
        "attachments": attachments,
        "status_history": history,
        "referrals": referrals,
        "notes": notes,
        "can_edit": editable,
        "closed": closed,
        "stage_timeline": timeline,
        "allowed_stages": allowed_next_stages(r["stage"], r["match_result"], closed) if editable else [],
        "missing_fields": missing_fields(resume),
        # 人工編輯：可編輯的條件（人資、未結案）；人工修改過的欄位與待覆蓋的匯入值
        "can_edit_fields": editable and not closed,
        "manual_fields": edit_module.manual_fields(conn, resume_id),
        "import_conflicts": edit_module.conflicts(conn, resume_id),
        "history_check": history_check(conn, resume_id),
        "referrable": referrable,
        "can_close": editable and not closed,
        "can_restore": editable and closed,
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
