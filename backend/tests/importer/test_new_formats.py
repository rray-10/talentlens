# 新版信件格式：平台簡短通知（A/B/D）、純文字轉寄、同事往來信，以及讀不到姓名時的防呆。
from __future__ import annotations

import sqlite3
from email.message import EmailMessage

from backend.features.importer import store
from backend.features.importer.eml import read_eml
from backend.features.importer.models import ParsedResume

from .test_store import conn  # noqa: F401  （conn 是 fixture）

_counter = iter(range(1, 1000))


def _mail(subject: str, sender: str, text: str, html: str | None = None) -> bytes:
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = "hr-recruit@company.example.com"
    msg["Subject"] = subject
    msg["Date"] = "Sat, 03 Oct 2026 09:12:00 +0800"
    msg["Message-ID"] = f"<new-format-{next(_counter)}@test>"
    msg.set_content(text)
    if html:
        msg.add_alternative(html, subtype="html")
    return msg.as_bytes()


def _resume(conn: sqlite3.Connection, resume_id: int | None) -> sqlite3.Row:  # noqa: F811
    assert resume_id is not None
    return conn.execute("SELECT * FROM resumes WHERE id = ?", (resume_id,)).fetchone()


B_NOTICE = "應徵通知\n應徵日期：2026/10/03\n職缺：Java後端工程師\n應徵者：吳承翰\n工作年資：4 年\n履歷摘要：建立營運儀表板。\n"
D_NOTICE = (
    "應徵履歷\n職缺：專案管理師\n候選人：沈語珊\n工作年資：7 年\n學歷：國立臺北大學 公共行政暨政策學系\n"
    "技能：跨部門協作、時程管理\n工作經歷：遠山顧問｜專案經理｜2019/06–2026/10\n國籍：某國\n"
)


def test_b_summary_notice_is_parsed_not_blank(conn: sqlite3.Connection) -> None:  # noqa: F811
    # B 新版：寄件者與主旨像舊版表格，但內容是純文字摘要（也附 HTML）
    raw = _mail("B人力銀行應徵履歷－吳承翰【Java後端工程師｜台北】", "B人力銀行 <talents@bank-b.example.com>",
                B_NOTICE, html=f"<html><body><pre>{B_NOTICE}</pre></body></html>")
    result = store.import_eml(conn, raw, client=None)
    row = _resume(conn, result.resume_id)
    assert (row["name"], row["platform_title"], row["source"]) == ("吳承翰", "Java後端工程師", "111")
    assert result.job_id == 1
    # 摘要通知沒有學歷，最高學歷為必要欄位（A10）：標示履歷資料不完整，完整度留空
    assert (row["completeness"], row["needs_manual_fill"], row["parse_failed"]) == (None, 1, 1)
    assert row["applied_at"] == "2026-10-03 00:00:00"
    assert row["experience_min_years"] is None  # 平台只寫總年資，不當成正職年資
    assert any("平台查看" in w for w in result.warnings)


def test_d_summary_notice_fields_and_no_sensitive(conn: sqlite3.Connection) -> None:  # noqa: F811
    raw = _mail("【D人才網】應徵履歷－專案管理師（專案管理部｜沈語珊）", "D人才網 <service@talent-d.example.com>", D_NOTICE)
    result = store.import_eml(conn, raw, client=None)
    row = _resume(conn, result.resume_id)
    assert (row["school"], row["major"], row["experience_range"]) == ("國立臺北大學", "公共行政暨政策學系", "7年")
    assert "nationality" not in row.keys()  # 國籍不建欄位（CLAUDE.md 規則 5）
    exp = conn.execute("SELECT company, title, start_month, end_month FROM work_experiences WHERE resume_id = ?",
                       (result.resume_id,)).fetchone()
    assert tuple(exp) == ("遠山顧問", "專案經理", "2019-06", "2026-10")


def test_a_notice_without_resume_tells_hr_to_download(conn: sqlite3.Connection) -> None:  # noqa: F811
    text = "您好，\n\n有新夥伴應徵您的職缺。\n職缺名稱：前端工程師\n部門：產品研發部\n應徵者：林沛晴\n應徵時間：2026/10/03 09:12\n\n請登入招募平台查看履歷。\n"
    raw = _mail("【A人力銀行】新夥伴應徵您的職缺「前端工程師｜產品研發部」", "A人力銀行通知 <jobbank@bank-a.example.com>", text)
    result = store.import_eml(conn, raw, client=None)
    assert result.outcome == "新增"
    row = _resume(conn, result.resume_id)
    assert (row["name"], row["applied_at"], row["needs_manual_fill"]) == ("林沛晴", "2026-10-03 09:12:00", 1)
    assert any("下載完整履歷" in w for w in result.warnings)


def test_plain_text_forward_keeps_platform_and_referrer(conn: sqlite3.Connection) -> None:  # noqa: F811
    text = (
        "Hi 招募團隊，\n\n轉寄一位應徵者資料。\n\n--- 轉寄郵件 ---\n寄件者：talents@bank-b.example.com\n"
        "職缺：商務開發\n候選人：莊凱文\n年資：4 年\n技能：合作洽談、商業提案\n\n謝謝。\n"
    )
    raw = _mail("FW: 【B人力銀行】應徵履歷－莊凱文【商務開發】", "林怡君 HR <yijun.lin@company.example.com>", text)
    result = store.import_eml(conn, raw, client=None)
    row = _resume(conn, result.resume_id)
    assert (row["name"], row["source"], row["platform_title"]) == ("莊凱文", "111", "商務開發")
    assert "yijun.lin@company.example.com" in row["referrer"]


def test_colleague_status_mail_is_not_a_candidate(conn: sqlite3.Connection) -> None:  # noqa: F811
    text = "招募團隊您好：\n\n候選人 邱柏勳 已確認仍有意願。\n工作年資：3 年\n"
    raw = _mail("候選人資料確認｜邱柏勳－技術寫作專員", "王書記 招募專員 <shuchi.wang@company.example.com>", text)
    result = store.import_eml(conn, raw, client=None)
    assert result.outcome == "非應徵信"
    assert conn.execute("SELECT COUNT(*) FROM resumes").fetchone()[0] == 0


def test_unknown_mail_is_reported_with_subject(conn: sqlite3.Connection) -> None:  # noqa: F811
    raw = _mail("隨便一封信", "someone@elsewhere.example.com", "哈囉")
    result = store.import_eml(conn, raw, client=None)
    assert (result.outcome, result.note) == ("不支援的格式", "隨便一封信")


def test_guard_marks_missing_name_as_failed() -> None:
    resume = store._guard(ParsedResume(source="B 人力銀行", platform_title="Java後端工程師"))
    assert resume.parse_failed
    assert any("讀不到姓名" in w for w in resume.warnings)
    ok = store._guard(ParsedResume(source="B 人力銀行", name="王小明", platform_title="Java後端工程師"))
    assert not ok.parse_failed and ok.warnings == []


def test_guard_blank_record_is_never_complete(conn: sqlite3.Connection) -> None:  # noqa: F811
    # 平台信但只有標題、沒有姓名：照樣建檔（不漏人），但標解析失敗、待人工補填，不准顯示「完整」
    raw = _mail("B人力銀行應徵履歷－某某【Java後端工程師】", "B人力銀行 <talents@bank-b.example.com>", "職缺：Java後端工程師\n")
    result = store.import_eml(conn, raw, client=None)
    row = _resume(conn, result.resume_id)
    assert (row["parse_failed"], row["needs_manual_fill"], row["completeness"]) == (1, 1, None)


def test_read_eml_sanity() -> None:
    mail = read_eml(_mail("x", "a@b.example.com", "內文"))
    assert mail.body_text and "內文" in mail.body_text
