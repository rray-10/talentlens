# 同事轉寄（還原原平台與原始投遞時間）、平台通知（非應徵信）、應徵者追問。
from __future__ import annotations

import sqlite3
from email.message import EmailMessage

from backend.features.importer import store
from backend.features.importer.forward import parse_chinese_datetime

from .test_parsers_bcd import C_HTML
from .test_store import conn, make_eml  # noqa: F401  （conn 是 fixture）


def _mail(subject: str, sender: str, html: str | None = None, text: str = "", date: str = "Sun, 04 Oct 2026 22:05:00 +0800",
          message_id: str = "<x@test>") -> bytes:
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"], msg["Date"], msg["Message-ID"] = (
        sender, "hr@company.example.com", subject, date, message_id,
    )
    msg.set_content(text or "請使用支援 HTML 的郵件軟體檢視本信件。")
    if html:
        msg.add_alternative(html, subtype="html")
    return msg.as_bytes()


def _forward_of_c() -> bytes:
    header = (
        '<html><body><div style="font-size:14px"><p>Amy</p><hr>'
        '<p style="font-size:13px"><b>寄件者:</b> C打工平台 &lt;service@parttime-c.example.com&gt;<br>'
        "<b>寄件日期:</b> 2026年9月30日 下午 08:15<br>"
        "<b>收件者:</b> Amy &lt;amy@company.example.com&gt;<br>"
        "<b>主旨:</b> 新夥伴應徵了您的職缺「『兼職-客服專員』客服平台諮詢專線｜台北,近捷運內湖站 (09-30)」，快來看看吧！</p></div>"
    )
    body = C_HTML.replace("<html><body>", "")
    return _mail("轉寄: 新夥伴應徵了您的職缺「『兼職-客服專員』…」，快來看看吧！",
                 '"Amy.Lin 林佳慧" <amy.lin@company.example.com>', header + body, message_id="<fw@test>")


def test_chinese_datetime() -> None:
    assert parse_chinese_datetime("2026年9月30日 下午 08:15").strftime("%Y-%m-%d %H:%M") == "2026-09-30 20:15"
    assert parse_chinese_datetime("2026年10月3日 上午 12:05").strftime("%H:%M") == "00:05"


def test_forward_uses_original_platform_and_time(conn: sqlite3.Connection) -> None:  # noqa: F811
    result = store.import_eml(conn, _forward_of_c())
    assert result.outcome == "新增"
    row = conn.execute("SELECT * FROM resumes WHERE id = ?", (result.resume_id,)).fetchone()
    assert row["source"] == "小雞上工"  # 原始平台（舊名稱 C 打工平台），不是「轉寄人」
    assert row["name"] == "陳小美"
    assert row["received_at"] == "2026-09-30 20:15:00"  # 原始投遞時間，不是轉寄的 10/04
    assert "amy.lin@company.example.com" in row["referrer"]
    mail = conn.execute("SELECT sender, received_at FROM emails WHERE resume_id = ?", (result.resume_id,)).fetchone()
    assert "amy.lin" in mail["sender"] and mail["received_at"] == "2026-10-04 22:05:00"  # 信件本身照實記


def test_platform_notice_is_recorded_not_a_candidate(conn: sqlite3.Connection) -> None:  # noqa: F811
    raw = _mail("【A人力銀行職缺提醒】您的職缺「『前端工程師』研發部｜台北」將於 2026/10/10 到期下架",
                "A人力銀行 <jobbank@bank-a.example.com>", "<p>提醒</p>", message_id="<notice@test>")
    result = store.import_eml(conn, raw)
    assert result.outcome == "非應徵信" and "到期" in (result.note or "")
    assert conn.execute("SELECT COUNT(*) FROM resumes").fetchone()[0] == 0
    assert conn.execute("SELECT kind FROM processed_messages WHERE message_id = '<notice@test>'").fetchone()[0] == "非應徵信"


def test_followup_attaches_to_existing_resume_and_marks_unread(conn: sqlite3.Connection) -> None:  # noqa: F811
    first = store.import_eml(conn, make_eml("<m1@test>"))
    conn.execute("UPDATE resumes SET is_read = 1 WHERE id = ?", (first.resume_id,))
    conn.commit()
    reply = _mail("Re: 應徵 Java 後端工程師", "王小明 <ming.wang@example.com>", text="請問有收到履歷嗎？",
                  message_id="<re@test>")
    result = store.import_eml(conn, reply)
    assert (result.outcome, result.resume_id) == ("追問", first.resume_id)
    assert conn.execute("SELECT COUNT(*) FROM resumes").fetchone()[0] == 1  # 不建新候選人
    assert conn.execute("SELECT is_read FROM resumes WHERE id = ?", (first.resume_id,)).fetchone()[0] == 0
    assert conn.execute("SELECT kind FROM emails WHERE message_id = '<re@test>'").fetchone()[0] == "追問"


def test_followup_without_resume_is_retried_later(conn: sqlite3.Connection) -> None:  # noqa: F811
    reply = _mail("Re: 應徵 Java 後端工程師", "王小明 <ming.wang@example.com>", text="有收到嗎？", message_id="<re@test>")
    assert store.import_eml(conn, reply).outcome == "追問（找不到原應徵信）"
    store.import_eml(conn, make_eml("<m1@test>"))  # 原應徵信之後才進來
    assert store.import_eml(conn, reply).outcome == "已處理過"  # 原應徵信進來時已自動掛上（見 test_pending_followup）
