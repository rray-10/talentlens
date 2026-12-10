# 匯入一封信：保存原始檔 → 去重 → 解析 → 寫入資料庫。
#
# 寫入的層次：
#   原始層  data/emails/raw/ 的 .eml 原檔、emails（整封內文）、attachments、email_raw_fields（第 1 段全部欄位）
#   整理層  resumes、work_experiences、resume_skills、resume_languages（系統與用人主管看的欄位）
#   紀錄    processed_messages（每封信都記，含非應徵信與失敗）
#
# email_raw_fields 需要 migration（欣芮），尚未建立時自動略過，其他照常寫入。
from __future__ import annotations

import hashlib
import re
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from backend import db
from backend.features.jobs.normalize import normalize_title

from .classify import classify, sender_address
from .eml import RawEmail, read_eml
from .forward import unwrap
from .llm import LLMClient, default_client
from .models import ParsedResume
from .parsers import bank_a, bank_b, freeform, notice, part_c, talent_d

RAW_DIR = "emails/raw"  # 相對於 data/（已在 .gitignore 排除）
ATTACHMENT_DIR = "emails/attachments"
MAX_ATTACHMENT = 10 * 1024 * 1024
MAX_RETRY = 3


@dataclass
class ImportResult:
    message_id: str
    outcome: str  # 新增／重複投遞／已處理過／不支援的格式／處理失敗
    resume_id: int | None = None
    job_id: int | None = None
    duplicate_of: int | None = None
    warnings: list[str] = field(default_factory=list)
    error: str | None = None
    note: str | None = None  # 給 HR 看的說明，例如非應徵信的主旨、轉寄人


def _now(conn: sqlite3.Connection) -> str:
    return conn.execute("SELECT datetime('now','+8 hours')").fetchone()[0]


def _save_raw(raw: bytes, received_month: str) -> str:
    """原檔以內容雜湊命名，同一封信重複匯入不會產生多份。回傳相對於 data/ 的路徑。"""
    digest = hashlib.sha256(raw).hexdigest()[:32]
    relative = f"{RAW_DIR}/{received_month}/{digest}.eml"
    target = db.ROOT / "data" / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        target.write_bytes(raw)
    return relative


PARSERS = (bank_a, bank_b, part_c, talent_d)


def _parse(mail: RawEmail, client: LLMClient | None) -> tuple[ParsedResume, dict[str, dict[str, str]], set[str]] | None:
    """依來源選解析器。回傳（統一格式, 第 1 段原始欄位, 敏感欄位路徑）；不認得的格式回傳 None。"""
    if freeform.matches(mail.subject, mail.sender):  # 內推、自薦：交給 AI（沒有 AI 時照樣建檔）
        raw = freeform.extract_raw(mail)
        return _guard(freeform.to_resume(raw, mail, client)), raw.flat(), set()
    for parser in PARSERS:
        if parser.matches(mail.subject, mail.sender) and mail.body_html:
            raw = parser.extract_raw(mail.body_html)
            resume = parser.to_resume(raw, mail.received_at)
            if resume.name:
                sensitive = parser.sensitive_paths(raw) if hasattr(parser, "sensitive_paths") else set(parser.SENSITIVE)
                return _guard(resume), raw.flat(), sensitive
            break  # 寄件者與主旨像舊版表格，但讀不到姓名：多半是新版的簡短通知，改用下面的方式
    source = notice.source_of(mail.sender)
    if source and mail.body_text:
        resume = notice.to_resume(mail.body_text, source, mail.received_at)
        if resume.name or resume.platform_title:
            return _guard(resume), {}, set()
    return None


def _unsupported_resume(target: RawEmail) -> ParsedResume:
    """手動匯入遇到尚無解析器的格式：無來源、無職缺，標示解析失敗，交給 HR 人工確認。"""
    resume = ParsedResume(source=None, parse_failed=True, email=sender_address(target.sender))
    resume.warnings.append("格式尚未支援，請人工確認並補填")
    return resume


def _guard(resume: ParsedResume) -> ParsedResume:
    """防呆：讀不到姓名或應徵職缺，代表格式可能改了。不准存成「完整」，改標解析失敗交給 HR 確認。"""
    missing = [label for label, value in (("姓名", resume.name), ("應徵職缺", resume.platform_title)) if not value]
    if missing and not resume.parse_failed:
        resume.parse_failed = True
        resume.warnings.append(f"讀不到{'與'.join(missing)}，信件格式可能改版，請人工確認並補填")
    return resume


def match_job(conn: sqlite3.Connection, source: str, platform_title: str | None) -> int | None:
    """ARCHITECTURE.md 22.4：同來源原文相同 → 對應；正規化後唯一對應一個職缺 → 對應；否則待指派。"""
    if not platform_title:
        return None
    row = conn.execute(
        "SELECT job_id FROM job_aliases WHERE source = ? AND platform_title = ?", (source, platform_title)
    ).fetchone()
    if row:
        return row["job_id"]
    # A、C 的職稱包在『』裡（『Java後端工程師』研發部）→ 取括號內；
    # D 的括號沒關（前端工程師（Frontend Engineer｜…）→ 取第一個括號前
    keys = {normalize_title(platform_title)}
    inner = re.search(r"『([^』]+)』", platform_title)
    if inner:
        keys.add(normalize_title(inner.group(1)))
    keys.add(normalize_title(re.split(r"[（(]", platform_title, maxsplit=1)[0]))
    keys.discard("")
    candidates: set[int] = set()
    for alias in conn.execute("SELECT job_id, normalized_title FROM job_aliases").fetchall():
        if alias["normalized_title"] in keys:
            candidates.add(alias["job_id"])
    for job in conn.execute("SELECT id, title FROM jobs").fetchall():
        if normalize_title(job["title"]) in keys:
            candidates.add(job["id"])
    return candidates.pop() if len(candidates) == 1 else None


def _find_duplicate(conn: sqlite3.Connection, resume: ParsedResume, job_id: int | None) -> int | None:
    """同一人投同一職缺：Email 或電話相同，且職缺相同（待指派時比平台職稱）。回傳最早那筆的 id。"""
    if not resume.email and not resume.phone:
        return None
    if job_id is not None:
        job_clause, job_value = "job_id = ?", job_id
    else:
        job_clause, job_value = "job_id IS NULL AND platform_title = ?", resume.platform_title
    row = conn.execute(
        f"SELECT id FROM resumes WHERE {job_clause} AND duplicate_of IS NULL "
        "AND ((email IS NOT NULL AND email = ?) OR (phone IS NOT NULL AND phone = ?)) ORDER BY id LIMIT 1",
        (job_value, resume.email, resume.phone),
    ).fetchone()
    return row["id"] if row else None


_RESUME_COLUMNS = (
    "source platform_title applied_at platform_code referrer name english_name email phone residence "
    "employment_status work_type expected_salary salary_negotiable expected_salary_amount available_date "
    "desired_location available_shifts contact_time school major degree graduation_year other_education "
    "experience_range experience_min_years certificates driving_license links cover_letter autobiography"
).split()


def _insert_resume(
    conn: sqlite3.Connection, resume: ParsedResume, received_at: str, job_id: int | None,
    duplicate_of: int | None, imported_by: int | None,
) -> int:
    values = {column: getattr(resume, column) for column in _RESUME_COLUMNS}
    for flag in ("salary_negotiable",):
        if values[flag] is not None:
            values[flag] = int(values[flag])
    values.update(
        job_id=job_id,
        duplicate_of=duplicate_of,
        received_at=received_at,
        completeness=None if resume.parse_failed else (
            "部分" if resume.manual_fill or resume.source in ("C 打工平台", "D 人才網") else "完整"
        ),
        parse_failed=int(resume.parse_failed),
        needs_manual_fill=int(resume.source == "自行投遞" or resume.manual_fill or resume.parse_failed),
        imported_by=imported_by,
        imported_at=_now(conn) if imported_by else None,
    )
    columns = ", ".join(values)
    marks = ", ".join("?" for _ in values)
    cursor = conn.execute(f"INSERT INTO resumes ({columns}) VALUES ({marks})", tuple(values.values()))
    resume_id = int(cursor.lastrowid or 0)
    _insert_children(conn, resume_id, resume)
    return resume_id


def _insert_children(conn: sqlite3.Connection, resume_id: int, resume: ParsedResume) -> None:
    """經歷、技能、語言。"""
    for exp in resume.experiences:
        conn.execute(
            "INSERT INTO work_experiences (resume_id, company, title, start_month, end_month, is_current,"
            " industry, company_size, description) VALUES (?,?,?,?,?,?,?,?,?)",
            (resume_id, exp.company, exp.title, exp.start_month, exp.end_month, int(exp.is_current),
             exp.industry, exp.company_size, exp.description),
        )
    for skill in dict.fromkeys(resume.skills):  # 去重但保留順序
        conn.execute("INSERT OR IGNORE INTO resume_skills (resume_id, skill) VALUES (?, ?)", (resume_id, skill))
    for lang in resume.languages:
        conn.execute(
            "INSERT OR IGNORE INTO resume_languages (resume_id, language, listening, speaking, reading, writing)"
            " VALUES (?,?,?,?,?,?)",
            (resume_id, lang.language, lang.listening, lang.speaking, lang.reading, lang.writing),
        )


def _insert_raw_fields(conn: sqlite3.Connection, email_id: int, sections: dict[str, dict[str, str]],
                       sensitive: set[str]) -> None:
    """第 1 段的全部欄位原樣保存。性別、年齡等標記 is_sensitive = 1：不顯示、不評分、不給用人主管。
    表尚未建立（待 migration）時略過。"""
    if not db._table_exists(conn, "email_raw_fields"):
        return
    for section, values in sections.items():
        for key, value in values.items():
            path = key if section == "表頭" else f"{section}.{key}"
            conn.execute(
                "INSERT INTO email_raw_fields (email_id, section, field, value, is_sensitive) VALUES (?,?,?,?,?)",
                (email_id, section, key, value, int(path in sensitive)),
            )


def _record(conn: sqlite3.Connection, message_id: str, kind: str, resume_id: int | None,
            imported_by: int | None, error: str | None = None) -> None:
    via = "匯入" if imported_by else "自動收信"
    conn.execute(
        "INSERT INTO processed_messages (message_id, kind, resume_id, via, imported_by, last_error)"
        " VALUES (?,?,?,?,?,?) ON CONFLICT(message_id) DO UPDATE SET kind = excluded.kind,"
        " resume_id = excluded.resume_id, last_error = excluded.last_error,"
        " retry_count = CASE WHEN excluded.kind = '處理失敗' THEN min(retry_count + 1, 3) ELSE retry_count END,"
        " processed_at = datetime('now','+8 hours')",
        (message_id, kind, resume_id, via, imported_by, error),
    )


_DEFAULT = object()


def import_eml(conn: sqlite3.Connection, raw: bytes, imported_by: int | None = None,
               client: LLMClient | None | object = _DEFAULT) -> ImportResult:
    """client：自由格式（內推、自薦）用的 AI；預設讀 .env 的 GEMINI_API_KEY，傳 None 表示不用 AI。"""
    if client is _DEFAULT:
        client = default_client()
    mail = read_eml(raw)
    message_id = mail.message_id or "sha256:" + hashlib.sha256(raw).hexdigest()
    done = conn.execute(
        "SELECT kind, resume_id, retry_count FROM processed_messages WHERE message_id = ?", (message_id,)
    ).fetchone()
    # 處理失敗可重試；追問信當時找不到原履歷的，也再找一次
    retry_failed = done and done["kind"] == "處理失敗" and done["retry_count"] < MAX_RETRY
    retry_followup = done and done["kind"] == "追問" and done["resume_id"] is None
    if done and not (retry_failed or retry_followup):
        return ImportResult(message_id, "已處理過", resume_id=done["resume_id"])

    kind = classify(mail)
    if kind == "非應徵信":
        with conn:
            _save_raw(raw, mail.received_at.strftime("%Y%m"))
            _record(conn, message_id, "非應徵信", None, imported_by)
        return ImportResult(message_id, "非應徵信", note=mail.subject)
    if kind == "追問":
        return _import_followup(conn, raw, mail, message_id, imported_by)

    forwarded = unwrap(mail)
    target = forwarded.original if forwarded else mail  # 轉寄信：用原信的平台、主旨、投遞時間
    parsed = _parse(target, client)  # type: ignore[arg-type]
    if parsed is None:
        if imported_by is None:
            # 自動收信／資料夾批次：還沒有對應的解析器，不記錄，之後加上解析器重跑即可處理
            return ImportResult(message_id, "不支援的格式", note=mail.subject)
        # 手動匯入：不可略過（規格 22.5），建立「待指派＋解析失敗」履歷，信件與原檔照樣保留給 HR 處理
        parsed = (_unsupported_resume(target), {}, set())
    resume, sections, sensitive = parsed
    if forwarded and not resume.referrer:
        resume.referrer = forwarded.forwarded_by  # schema：同事轉寄時記轉寄人
    received_at = target.received_at.strftime("%Y-%m-%d %H:%M:%S")
    try:
        with conn:  # 一封信一個交易：任何一步失敗就全部不寫
            raw_path = _save_raw(raw, mail.received_at.strftime("%Y%m"))
            job_id = match_job(conn, resume.source, resume.platform_title)
            duplicate_of = _find_duplicate(conn, resume, job_id)
            resume_id = _insert_resume(conn, resume, received_at, job_id, duplicate_of, imported_by)
            cursor = conn.execute(
                "INSERT INTO emails (resume_id, kind, message_id, subject, sender, body_text, body_html,"
                " raw_path, received_at, imported_by) VALUES (?, '應徵', ?, ?, ?, ?, ?, ?, ?, ?)",
                (resume_id, message_id, mail.subject, mail.sender, mail.body_text, mail.body_html,
                 raw_path, mail.received_at.strftime("%Y-%m-%d %H:%M:%S"), imported_by),
            )
            email_id = int(cursor.lastrowid or 0)
            _insert_raw_fields(conn, email_id, sections, sensitive)
            _save_attachments(conn, email_id, target)
            _record(conn, message_id, "應徵", resume_id, imported_by)
    except sqlite3.Error as exc:
        with conn:
            _record(conn, message_id, "處理失敗", None, imported_by, str(exc)[:500])
        return ImportResult(message_id, "處理失敗", error=str(exc))
    return ImportResult(
        message_id, "重複投遞" if duplicate_of else "新增", resume_id=resume_id, job_id=job_id,
        duplicate_of=duplicate_of, warnings=resume.warnings,
        note=f"同事轉寄：{forwarded.forwarded_by}" if forwarded else None,
    )


def _import_followup(conn: sqlite3.Connection, raw: bytes, mail: RawEmail, message_id: str,
                     imported_by: int | None) -> ImportResult:
    """追問信：依寄件人 Email 找他最近一筆履歷，掛在底下（觸發器會把履歷改回未讀）。
    找不到時只記錄，等原應徵信匯入後重跑會再找一次。"""
    address = sender_address(mail.sender)
    row = conn.execute(
        "SELECT id FROM resumes WHERE email = ? ORDER BY received_at DESC LIMIT 1", (address,)
    ).fetchone() if address else None
    with conn:
        raw_path = _save_raw(raw, mail.received_at.strftime("%Y%m"))
        if row is None:
            _record(conn, message_id, "追問", None, imported_by, "找不到原應徵信")
            return ImportResult(message_id, "追問（找不到原應徵信）", note=mail.subject)
        conn.execute(
            "INSERT INTO emails (resume_id, kind, message_id, subject, sender, body_text, body_html,"
            " raw_path, received_at, imported_by) VALUES (?, '追問', ?, ?, ?, ?, ?, ?, ?, ?)",
            (row["id"], message_id, mail.subject, mail.sender, mail.body_text, mail.body_html, raw_path,
             mail.received_at.strftime("%Y-%m-%d %H:%M:%S"), imported_by),
        )
        _record(conn, message_id, "追問", row["id"], imported_by)
    return ImportResult(message_id, "追問", resume_id=row["id"], note=mail.subject)


def _save_attachments(conn: sqlite3.Connection, email_id: int, mail: RawEmail) -> None:
    """只收 PDF、DOCX，單檔 10 MB（schema 規則）；其他附件不存，原檔裡仍保留。"""
    for attachment in mail.attachments:
        name = Path(attachment.file_name).name  # 去掉路徑，避免寫到別的資料夾
        if not name.lower().endswith((".pdf", ".docx")) or len(attachment.data) > MAX_ATTACHMENT:
            continue
        digest = hashlib.sha256(attachment.data).hexdigest()[:16]
        relative = f"{ATTACHMENT_DIR}/{digest}_{name}"
        target = db.ROOT / "data" / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            target.write_bytes(attachment.data)
        conn.execute(
            "INSERT INTO attachments (email_id, file_name, file_path, mime_type, file_size) VALUES (?,?,?,?,?)",
            (email_id, name, relative, attachment.mime_type, len(attachment.data)),
        )


def _effective_time(raw: bytes) -> datetime:
    mail = read_eml(raw)
    forwarded = unwrap(mail)
    return forwarded.original.received_at if forwarded else mail.received_at


def import_folder(conn: sqlite3.Connection, folder: Path, imported_by: int | None = None,
                  client: LLMClient | None | object = _DEFAULT) -> list[ImportResult]:
    """依投遞時間由早到晚匯入（轉寄信用原始投遞時間），重複投遞時「最早的那次」才會是主要那筆。"""
    raws = [path.read_bytes() for path in folder.glob("*.eml")]
    raws.sort(key=_effective_time)
    if client is _DEFAULT:
        client = default_client()
    return [import_eml(conn, raw, imported_by, client) for raw in raws]


def reparse_failed(conn: sqlite3.Connection, client: LLMClient | None | object = _DEFAULT) -> list[int]:
    """之前 AI 失敗（或當時沒設定 AI）的內推／自薦，用原始 .eml 再解析一次。
    只填入目前是空白的欄位（HR 已手動填的不覆蓋）；成功才取消「解析失敗」標記。回傳補好的履歷 id。"""
    if client is _DEFAULT:
        client = default_client()
    if client is None:
        return []
    fixed: list[int] = []
    rows = conn.execute(
        "SELECT r.id, e.raw_path FROM resumes r JOIN emails e ON e.resume_id = r.id AND e.kind = '應徵' "
        "WHERE r.parse_failed = 1 AND r.source IN ('內推', '自行投遞') AND e.raw_path IS NOT NULL"
    ).fetchall()
    for row in rows:
        path = db.ROOT / "data" / row["raw_path"]
        if not path.is_file():
            continue
        mail = read_eml(path.read_bytes())
        forwarded = unwrap(mail)
        target = forwarded.original if forwarded else mail
        resume = freeform.to_resume(freeform.extract_raw(target), target, client)  # type: ignore[arg-type]
        if resume.parse_failed:
            continue
        current = dict(conn.execute("SELECT * FROM resumes WHERE id = ?", (row["id"],)).fetchone())
        updates = {
            column: getattr(resume, column) for column in _RESUME_COLUMNS
            if current.get(column) is None and getattr(resume, column) is not None
        }
        if updates.get("salary_negotiable") is not None:
            updates["salary_negotiable"] = int(updates["salary_negotiable"])
        with conn:
            sets = ", ".join(f"{column} = ?" for column in updates)
            conn.execute(
                f"UPDATE resumes SET {sets + ', ' if sets else ''}parse_failed = 0, completeness = '完整' WHERE id = ?",
                (*updates.values(), row["id"]),
            )
            if not conn.execute("SELECT 1 FROM work_experiences WHERE resume_id = ?", (row["id"],)).fetchone():
                _insert_children(conn, row["id"], resume)
        fixed.append(row["id"])
    return fixed
