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
import json
import os
import re
import sqlite3
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from backend import db
from backend.features.jobs.normalize import normalize_title
from backend.features.resumes import edit as resume_edit

from .attachments import check_attachment
from .contact import normalize_email, normalize_phone
from .classify import classify, sender_address
from .eml import RawEmail, read_eml, scan_mail
from . import llm as llm_module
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
    outcome: str  # 新增／併入／已處理過／不支援的格式／處理失敗
    resume_id: int | None = None
    job_id: int | None = None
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


# 來源清單與資料庫 CHECK 一致（migration 0011）；其他來源一律歸為「其他（待確認）」
PLATFORMS = ("104", "111", "小雞上工", "內推", "自行投遞", "其他（待確認）")
# 解析器仍使用舊的平台名稱；寫入前統一轉成新的名稱（migration 0011 的對應相同）
_LEGACY_SOURCES = {"A 人力銀行": "104", "B 人力銀行": "111", "C 打工平台": "小雞上工", "D 人才網": "其他（待確認）"}


def normalize_source(source: str | None) -> str | None:
    if source is None:
        return None
    if source in PLATFORMS:
        return source
    return _LEGACY_SOURCES.get(source, "其他（待確認）")


def _find_same_person(conn: sqlite3.Connection, resume: ParsedResume, job_id: int | None) -> int | None:
    """同一人投同一職缺：Email 或電話任一相符（同一職缺；待指派時比平台職稱）。回傳履歷 id。

    同一人同一職缺只會有一筆履歷，之後的投遞記在 resume_deliveries。
    """
    if not resume.email and not resume.phone:
        return None
    if job_id is not None:
        job_clause, job_value = "job_id = ?", job_id
    else:
        job_clause, job_value = "job_id IS NULL AND platform_title = ?", resume.platform_title
    row = conn.execute(
        f"SELECT id FROM resumes WHERE {job_clause} "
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
    imported_by: int | None,
) -> int:
    values = {column: getattr(resume, column) for column in _RESUME_COLUMNS}
    for flag in ("salary_negotiable",):
        if values[flag] is not None:
            values[flag] = int(values[flag])
    values.update(
        job_id=job_id,
        received_at=received_at,
        completeness=None if resume.parse_failed else (
            "部分" if resume.manual_fill or resume.source in ("小雞上工", "其他（待確認）") else "完整"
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
    resume_edit.refresh_completeness(conn, resume_id)
    return resume_id


def _insert_children(conn: sqlite3.Connection, resume_id: int, resume: ParsedResume, skip: frozenset = frozenset()) -> None:
    """經歷、技能、語言。skip 為人工修改過、不覆蓋的欄位（work_experiences、skills、languages）。"""
    for exp in (resume.experiences if "work_experiences" not in skip else []):
        conn.execute(
            "INSERT INTO work_experiences (resume_id, company, title, start_month, end_month, is_current,"
            " industry, company_size, description) VALUES (?,?,?,?,?,?,?,?,?)",
            (resume_id, exp.company, exp.title, exp.start_month, exp.end_month, int(exp.is_current),
             exp.industry, exp.company_size, exp.description),
        )
    for skill in (dict.fromkeys(resume.skills) if "skills" not in skip else []):  # 去重但保留順序
        conn.execute("INSERT OR IGNORE INTO resume_skills (resume_id, skill) VALUES (?, ?)", (resume_id, skill))
    for lang in (resume.languages if "languages" not in skip else []):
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


def _add_email(conn: sqlite3.Connection, resume_id: int, message_id: str, mail: RawEmail, raw_path: str,
               imported_by: int | None) -> int:
    cursor = conn.execute(
        "INSERT INTO emails (resume_id, kind, message_id, subject, sender, body_text, body_html,"
        " raw_path, received_at, imported_by) VALUES (?, '應徵', ?, ?, ?, ?, ?, ?, ?, ?)",
        (resume_id, message_id, mail.subject, mail.sender, mail.body_text, mail.body_html,
         raw_path, mail.received_at.strftime("%Y-%m-%d %H:%M:%S"), imported_by),
    )
    return int(cursor.lastrowid or 0)


def _resume_content(resume: ParsedResume) -> dict[str, object]:
    """履歷內容（不含個資以外的欄位）；用於版本快照與最終版更新。"""
    values = {column: getattr(resume, column) for column in _RESUME_COLUMNS}
    if values["salary_negotiable"] is not None:
        values["salary_negotiable"] = int(values["salary_negotiable"])
    return values


def _stored_content(conn: sqlite3.Connection, resume_id: int) -> str:
    row = conn.execute(f"SELECT {', '.join(_RESUME_COLUMNS)} FROM resumes WHERE id = ?", (resume_id,)).fetchone()
    return json.dumps({column: row[column] for column in _RESUME_COLUMNS}, ensure_ascii=False)


def _add_delivery(conn: sqlite3.Connection, resume_id: int, email_id: int, resume: ParsedResume,
                  received_at: str, imported_by: int | None, merged: bool) -> None:
    """寫入一次投遞。最終版依投遞時間判定：比目前的最終版晚，才會更新履歷內容（舊版本存成快照）。
    併入已結案的履歷時，恢復成結案前的配對結果與流程階段（同一人重新應徵）。"""
    platform = resume.source if resume.source in PLATFORMS else "其他（待確認）"
    applied = resume.applied_at or received_at
    latest = conn.execute(
        "SELECT id, COALESCE(applied_at, received_at) AS t FROM resume_deliveries WHERE resume_id = ?"
        " ORDER BY COALESCE(applied_at, received_at) DESC, id DESC LIMIT 1",
        (resume_id,),
    ).fetchone()
    is_latest = latest is None or applied >= latest["t"]
    if latest is not None and is_latest:
        # 舊的最終版變成較早版本：保存其內容快照，供比對
        conn.execute("UPDATE resume_deliveries SET parsed_snapshot = ? WHERE id = ?",
                     (_stored_content(conn, resume_id), latest["id"]))
    snapshot = None if is_latest else json.dumps(_resume_content(resume), ensure_ascii=False, default=str)
    conn.execute(
        "INSERT INTO resume_deliveries (resume_id, email_id, platform, applied_at, received_at, parsed_snapshot)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (resume_id, email_id, platform, resume.applied_at, received_at, snapshot),
    )
    if is_latest and merged:
        _replace_content(conn, resume_id, resume, applied)
    if merged:
        _reopen_if_closed(conn, resume_id, imported_by)


def _imported_lists(resume: ParsedResume) -> dict[str, list]:
    """匯入檔中的經歷、技能、語言，格式與人工編輯相同（用來比對是否有差異）。"""
    return {
        "work_experiences": [
            {"company": e.company, "title": e.title, "start_month": e.start_month, "end_month": e.end_month,
             "is_current": int(bool(e.is_current)), "industry": e.industry, "company_size": e.company_size,
             "description": e.description}
            for e in resume.experiences
        ],
        "skills": list(dict.fromkeys(resume.skills)),
        "languages": [
            {"language": lang.language, "listening": lang.listening, "speaking": lang.speaking,
             "reading": lang.reading, "writing": lang.writing}
            for lang in resume.languages
        ],
    }


def _replace_content(conn: sqlite3.Connection, resume_id: int, resume: ParsedResume, applied: str) -> None:
    values = _resume_content(resume)
    values.update(
        platform_title=resume.platform_title,
        applied_at=applied,
        completeness=None if resume.parse_failed else (
            "部分" if resume.manual_fill or resume.source in ("小雞上工", "其他（待確認）") else "完整"
        ),
        parse_failed=int(resume.parse_failed),
        needs_manual_fill=int(resume.source == "自行投遞" or resume.manual_fill or resume.parse_failed),
    )
    # 人工修改過的欄位不被覆蓋：有差異者記在待覆蓋（人資可選擇執意覆蓋）
    manual = set(resume_edit.manual_fields(conn, resume_id))
    if manual:
        current = conn.execute("SELECT * FROM resumes WHERE id = ?", (resume_id,)).fetchone()
        for column in list(values):
            if column in manual:
                if not resume_edit._same(values[column], current[column]):
                    resume_edit.record_conflict(conn, resume_id, column, values[column])
                del values[column]
    assignments = ", ".join(f"{column} = ?" for column in values)
    conn.execute(f"UPDATE resumes SET {assignments} WHERE id = ?", (*values.values(), resume_id))
    resume_edit.refresh_completeness(conn, resume_id)
    skip: set[str] = set()
    imported = _imported_lists(resume)
    for field_name, table in (("work_experiences", "work_experiences"), ("skills", "resume_skills"),
                              ("languages", "resume_languages")):
        if field_name in manual:
            current_list = resume_edit._current_list(conn, resume_id, field_name)
            if not resume_edit._same(imported[field_name], current_list):
                resume_edit.record_conflict(conn, resume_id, field_name, imported[field_name])
            skip.add(field_name)
            continue
        conn.execute(f"DELETE FROM {table} WHERE resume_id = ?", (resume_id,))
    _insert_children(conn, resume_id, resume, frozenset(skip))


def _reopen_if_closed(conn: sqlite3.Connection, resume_id: int, imported_by: int | None) -> None:
    """同一人重新應徵同一職缺：已結案的履歷恢復成結案前的配對結果與流程階段（與還原相同）。"""
    row = conn.execute(
        "SELECT closed_at, close_reason, pre_close_match_result, pre_close_stage FROM resumes WHERE id = ?",
        (resume_id,),
    ).fetchone()
    if row is None or row["closed_at"] is None:
        return
    now = conn.execute("SELECT datetime('now','+8 hours')").fetchone()[0]
    conn.execute(
        "UPDATE resumes SET match_result = pre_close_match_result, stage = pre_close_stage,"
        " closed_at = NULL, close_reason = NULL, closed_by = NULL,"
        " pre_close_match_result = NULL, pre_close_stage = NULL, updated_by = ? WHERE id = ?",
        (imported_by, resume_id),
    )
    conn.execute(
        "INSERT INTO status_history (resume_id, event, source, operator_id, old_value, new_value, note, changed_at)"
        " VALUES (?, '還原', ?, ?, ?, ?, '重新投遞，恢復結案前的狀態', ?)",
        (resume_id, "手動" if imported_by else "系統", imported_by, row["close_reason"], row["pre_close_stage"], now),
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
    # 既有資料的 message_id 可能保留尖括號（<...>），新信件已去掉，兩種寫法都要比對
    done = conn.execute(
        "SELECT kind, resume_id, retry_count FROM processed_messages WHERE message_id IN (?, ?)",
        (message_id, f"<{message_id}>"),
    ).fetchone()
    # 處理失敗可重試；追問信當時找不到原履歷的，也再找一次
    retry_failed = done and done["kind"] == "處理失敗" and done["retry_count"] < MAX_RETRY
    retry_followup = done and done["kind"] == "追問" and done["resume_id"] is None
    # 不支援的格式：每次都重跑，之後補上解析器就會自動處理
    retry_unsupported = done and done["kind"] == "不支援的格式"
    if done and not (retry_failed or retry_followup or retry_unsupported):
        return ImportResult(message_id, "已處理過", resume_id=done["resume_id"], note=done["kind"])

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
    started = time.monotonic()  # DEV-PARSE-LOG
    parsed = _parse(target, client)  # type: ignore[arg-type]
    if parsed is None:
        # 還沒有對應的解析器：記錄下來（不建履歷），之後加上解析器重跑即可處理
        with conn:
            _record(conn, message_id, "不支援的格式", None, imported_by)
        _log_parse(conn, message_id, None, None, client, started, "不支援的格式")  # DEV-PARSE-LOG
        return ImportResult(message_id, "不支援的格式", note=mail.subject)
    resume, sections, sensitive = parsed
    resume.source = normalize_source(resume.source)
    # 工作類型：解析器用「全職」，改版後為「正職」（migration 0011）
    if resume.work_type == "全職":
        resume.work_type = "正職"
    # 聯絡方式先驗證再寫入：格式錯誤的不存（資料庫也會拒絕），並提醒 HR
    resume.email, email_problem = normalize_email(resume.email)
    resume.phone, phone_problem = normalize_phone(resume.phone)
    resume.warnings.extend(problem for problem in (email_problem, phone_problem) if problem)
    # 內文的隱藏文字與可疑提示詞：保留可見內容，但在警告中標出來，請 HR 留意
    scan = scan_mail(target)
    if scan.hidden_removed:
        resume.warnings.append(f"信件含 {scan.hidden_removed} 個隱藏內容（白字或透明等），已排除，請留意")
    resume.warnings.extend(f"內文含可疑字句（已保留，請留意）：{hint}" for hint in scan.injection_hints)
    if forwarded and not resume.referrer:
        resume.referrer = forwarded.forwarded_by  # schema：同事轉寄時記轉寄人
    # 附件的防毒與格式檢查在交易之外做（掃描可能耗時，不應持有寫入鎖）
    attachments, attachment_warnings = _prepare_attachments(target)
    resume.warnings.extend(attachment_warnings)
    received_at = target.received_at.strftime("%Y-%m-%d %H:%M:%S")
    try:
        with conn:  # 一封信一個交易：任何一步失敗就全部不寫
            raw_path = _save_raw(raw, mail.received_at.strftime("%Y%m"))
            job_id = match_job(conn, resume.source, resume.platform_title)
            existing = _find_same_person(conn, resume, job_id)
            if existing is None:
                resume_id = _insert_resume(conn, resume, received_at, job_id, imported_by)
                outcome = "新增"
            else:
                resume_id = existing
                outcome = "併入"
            email_id = _add_email(conn, resume_id, message_id, mail, raw_path, imported_by)
            _insert_raw_fields(conn, email_id, sections, sensitive)
            _save_attachments(conn, email_id, attachments)
            _add_delivery(conn, resume_id, email_id, resume, received_at, imported_by, merged=existing is not None)
            _record(conn, message_id, "應徵", resume_id, imported_by)
            # 追問先到的信：現在找到原履歷了，自動掛上
            _attach_pending_followups(conn, resume_id, resume.email, imported_by)
            # 配對判定（職缺條件）：新履歷或併入後的履歷重新判定
            from backend.features.resumes.matching import evaluate_resume

            evaluate_resume(conn, resume_id)
    except sqlite3.Error as exc:
        # 只記例外類別，不記錄例外文字（SQL、路徑等可能含個資或內部細節）
        problem = type(exc).__name__
        with conn:
            _record(conn, message_id, "處理失敗", None, imported_by, problem)
        _log_parse(conn, message_id, None, resume.source, client, started, "處理失敗", error=problem)  # DEV-PARSE-LOG
        return ImportResult(message_id, "處理失敗", error=f"寫入資料庫失敗（{problem}）")
    _log_parse(conn, message_id, resume_id, resume.source, client, started, outcome,  # DEV-PARSE-LOG
               filled=_filled_count(resume))
    return ImportResult(
        message_id, outcome, resume_id=resume_id, job_id=job_id, warnings=resume.warnings,
        note=f"同事轉寄：{forwarded.forwarded_by}" if forwarded else None,
    )


# DEV-PARSE-LOG 開發用（上線前移除）
def _dev_parse_log_enabled() -> bool:
    return os.environ.get("TL_DEV_PARSE_LOG") == "1"


def _filled_count(resume: ParsedResume) -> int:
    return sum(1 for value in vars(resume).values() if value not in (None, "", [], ()))


# DEV-PARSE-LOG 開發用（上線前移除）
def _log_parse(conn: sqlite3.Connection, message_id: str, resume_id: int | None, parser: str | None,
               client: object | None, started: float, outcome: str, filled: int | None = None,
               error: str | None = None) -> None:
    """開發用解析紀錄（TL_DEV_PARSE_LOG=1 才寫）。不存 Message-ID 原文、不存內容；表不存在時略過，移除功能不會影響匯入。"""
    if not _dev_parse_log_enabled():
        return
    provider, model = llm_module.describe(client)
    key = hashlib.sha256(message_id.encode("utf-8")).hexdigest()[:32]
    try:
        with conn:
            conn.execute(
                "INSERT INTO dev_parse_runs (message_key, resume_id, parser, ai_provider, ai_model, duration_ms,"
                " outcome, fields_filled, error) VALUES (?,?,?,?,?,?,?,?,?)",
                (key, resume_id, parser, provider, model, int((time.monotonic() - started) * 1000), outcome,
                 filled, (error or "")[:300] or None),
            )
    except sqlite3.OperationalError:
        pass  # 資料表已移除時照常匯入


def _attach_pending_followups(conn: sqlite3.Connection, resume_id: int, email: str | None,
                             imported_by: int | None) -> int:
    """把先前找不到原信的追問掛到這份新履歷底下。原檔不存在時保留待處理，不丟掉。不 commit。"""
    if not email:
        return 0
    rows = conn.execute(
        "SELECT message_id, raw_path, received_at FROM pending_followups WHERE sender_email = ?",
        (email.strip().lower(),),
    ).fetchall()
    attached = 0
    for row in rows:
        path = db.ROOT / "data" / row["raw_path"]
        if not path.is_file():
            continue
        mail = read_eml(path.read_bytes())
        conn.execute(
            "INSERT INTO emails (resume_id, kind, message_id, subject, sender, body_text, body_html,"
            " raw_path, received_at, imported_by) VALUES (?, '追問', ?, ?, ?, ?, ?, ?, ?, ?)",
            (resume_id, row["message_id"], mail.subject, mail.sender, mail.body_text, mail.body_html,
             row["raw_path"], row["received_at"], imported_by),
        )
        conn.execute(
            "UPDATE processed_messages SET kind = '追問', resume_id = ?, last_error = NULL WHERE message_id = ?",
            (resume_id, row["message_id"]),
        )
        conn.execute("DELETE FROM pending_followups WHERE message_id = ?", (row["message_id"],))
        attached += 1
    return attached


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
            if address:  # 先保存，等原應徵信進來時自動掛上
                conn.execute(
                    "INSERT OR IGNORE INTO pending_followups (message_id, sender_email, raw_path, received_at)"
                    " VALUES (?, ?, ?, ?)",
                    (message_id, address, raw_path, mail.received_at.strftime("%Y-%m-%d %H:%M:%S")),
                )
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


@dataclass(frozen=True)
class _PreparedAttachment:
    name: str
    mime_type: str
    data: bytes
    relative: str  # 相對於 data/ 的儲存路徑


def _prepare_attachments(mail: RawEmail) -> tuple[list[_PreparedAttachment], list[str]]:
    """只收 PDF、DOCX，單檔 10 MB（schema 規則）；其他附件不存，原檔裡仍保留。
    每個附件先檢查內容類型、壓縮炸彈與防毒（attachments.py）。不寫入資料庫；回傳可保存的附件與需要給 HR 看的警告。"""
    prepared: list[_PreparedAttachment] = []
    warnings: list[str] = []
    for attachment in mail.attachments:
        name = Path(attachment.file_name).name  # 去掉路徑，避免寫到別的資料夾
        if not name.lower().endswith((".pdf", ".docx")) or len(attachment.data) > MAX_ATTACHMENT:
            continue
        _, refused, found = check_attachment(attachment.data, name)
        warnings.extend(found)
        if refused:
            warnings.append(refused)
            continue
        digest = hashlib.sha256(attachment.data).hexdigest()[:16]
        relative = f"{ATTACHMENT_DIR}/{digest}_{name}"
        prepared.append(_PreparedAttachment(name, attachment.mime_type, attachment.data, relative))
    return prepared, warnings


def _save_attachments(conn: sqlite3.Connection, email_id: int, attachments: list[_PreparedAttachment]) -> None:
    """寫入附件檔與附件列。需在交易內呼叫；檔名以內容雜湊命名，重複的內容不會重複寫檔。"""
    for item in attachments:
        target = db.ROOT / "data" / item.relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            target.write_bytes(item.data)
        conn.execute(
            "INSERT INTO attachments (email_id, file_name, file_path, mime_type, file_size) VALUES (?,?,?,?,?)",
            (email_id, item.name, item.relative, item.mime_type, len(item.data)),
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
        manual = set(resume_edit.manual_fields(conn, row["id"]))
        updates = {
            column: getattr(resume, column) for column in _RESUME_COLUMNS
            if current.get(column) is None and getattr(resume, column) is not None and column not in manual
        }
        if updates.get("salary_negotiable") is not None:
            updates["salary_negotiable"] = int(updates["salary_negotiable"])
        # 與正常匯入相同的統一規則（見 import_eml）：工作類型「全職」→「正職」、平台名稱統一
        if updates.get("work_type") == "全職":
            updates["work_type"] = "正職"
        if "source" in updates:
            updates["source"] = normalize_source(updates["source"])
        with conn:
            sets = ", ".join(f"{column} = ?" for column in updates)
            conn.execute(
                f"UPDATE resumes SET {sets + ', ' if sets else ''}parse_failed = 0, completeness = '完整' WHERE id = ?",
                (*updates.values(), row["id"]),
            )
            if not conn.execute("SELECT 1 FROM work_experiences WHERE resume_id = ?", (row["id"],)).fetchone():
                _insert_children(conn, row["id"], resume, frozenset(manual & {"work_experiences", "skills", "languages"}))
        fixed.append(row["id"])
    return fixed
