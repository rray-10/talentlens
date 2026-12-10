# 匯入寫入資料庫：原始檔與原始內文保留、統一欄位寫入、職缺比對、重複投遞、去重、敏感欄位不落地。
from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from email.message import EmailMessage
from pathlib import Path

import pytest

from backend import db
from backend.features.importer import store

from .test_bank_a import SAMPLE_HTML

PROPOSED_RAW_TABLE = (Path(__file__).resolve().parents[3] / "docs" / "specs" / "匯入原始欄位表提案（給欣芮）.md")


def make_eml(message_id: str, html: str = SAMPLE_HTML, date: str = "Thu, 01 Oct 2026 09:30:00 +0800") -> bytes:
    msg = EmailMessage()
    msg["From"] = "王小明應徵履歷 <jobbank@bank-a.example.com>"
    msg["To"] = "hr@company.example.com"
    msg["Subject"] = "A人力銀行應徵履歷【『Java後端工程師』研發部｜台北】王小明(臺中市)"
    msg["Date"] = date
    msg["Message-ID"] = message_id
    msg.set_content("請使用支援 HTML 的郵件軟體檢視本信件。")
    msg.add_alternative(html, subtype="html")
    return msg.as_bytes()


@pytest.fixture
def conn(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[sqlite3.Connection]:
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "data" / "test.db")
    monkeypatch.setattr(db, "ROOT", tmp_path)  # 原始檔寫到暫存資料夾
    db.init_db()
    with closing(db.get_conn()) as c:
        c.execute(
            "INSERT INTO users (id, name, email, password_hash, role) VALUES (1, '招募', 'r@t.test', 'x', 'recruiter')"
        )
        c.execute(
            "INSERT INTO users (id, name, email, password_hash, role, department_id) VALUES "
            "(2, '主管', 'm@t.test', 'x', 'manager', (SELECT id FROM departments WHERE name = '研發部'))"
        )
        c.execute(
            "INSERT INTO jobs (id, title, department_id, recruiter_id, hiring_manager_id) VALUES "
            "(1, 'Java後端工程師', (SELECT id FROM departments WHERE name = '研發部'), 1, 2)"
        )
        c.commit()
        yield c


def test_import_writes_raw_and_unified_layers(conn: sqlite3.Connection, tmp_path: Path) -> None:
    raw = make_eml("<m1@test>")
    result = store.import_eml(conn, raw)
    assert result.outcome == "新增"
    assert result.job_id == 1  # 『Java後端工程師』研發部｜台北 → 職缺「Java後端工程師」

    resume = conn.execute("SELECT * FROM resumes WHERE id = ?", (result.resume_id,)).fetchone()
    assert (resume["name"], resume["phone"], resume["status"]) == ("王小明", "0912345678", "待篩選")
    assert resume["experience_min_years"] == 6
    assert resume["completeness"] == "完整"
    assert conn.execute("SELECT COUNT(*) FROM work_experiences WHERE resume_id = ?", (result.resume_id,)).fetchone()[0] == 3

    mail = conn.execute("SELECT * FROM emails WHERE resume_id = ?", (result.resume_id,)).fetchone()
    assert "王小明" in mail["body_html"]  # 原始內文完整保留
    assert (tmp_path / "data" / mail["raw_path"]).read_bytes() == raw  # 原始檔保留

    processed = conn.execute("SELECT kind, via FROM processed_messages WHERE message_id = '<m1@test>'").fetchone()
    assert (processed["kind"], processed["via"]) == ("應徵", "自動收信")
    assert result.warnings  # 自傳夾帶指令


def test_sensitive_values_not_in_unified_columns(conn: sqlite3.Connection) -> None:
    result = store.import_eml(conn, make_eml("<m1@test>"))
    row = dict(conn.execute("SELECT * FROM resumes WHERE id = ?", (result.resume_id,)).fetchone())
    flattened = " ".join(str(v) for v in row.values())
    for forbidden in ("29歲", "86年次"):
        assert forbidden not in flattened


def test_same_message_is_imported_once(conn: sqlite3.Connection) -> None:
    store.import_eml(conn, make_eml("<m1@test>"))
    again = store.import_eml(conn, make_eml("<m1@test>"))
    assert again.outcome == "已處理過"
    assert conn.execute("SELECT COUNT(*) FROM resumes").fetchone()[0] == 1


def test_same_person_same_job_is_linked_as_duplicate(conn: sqlite3.Connection) -> None:
    first = store.import_eml(conn, make_eml("<m1@test>"))
    second = store.import_eml(conn, make_eml("<m2@test>", date="Fri, 02 Oct 2026 10:00:00 +0800"))
    assert second.outcome == "重複投遞"
    assert second.duplicate_of == first.resume_id
    # 每次投遞都留紀錄：兩筆履歷、兩封信都在
    assert conn.execute("SELECT COUNT(*) FROM emails").fetchone()[0] == 2


def test_folder_import_orders_by_received_time_not_file_name(conn: sqlite3.Connection, tmp_path: Path) -> None:
    folder = tmp_path / "inbox"
    folder.mkdir()
    (folder / "a_later.eml").write_bytes(make_eml("<late@test>", date="Fri, 02 Oct 2026 10:00:00 +0800"))
    (folder / "b_earlier.eml").write_bytes(make_eml("<early@test>", date="Thu, 01 Oct 2026 09:00:00 +0800"))
    store.import_folder(conn, folder)
    rows = conn.execute(
        "SELECT r.id, r.duplicate_of, e.message_id FROM resumes r JOIN emails e ON e.resume_id = r.id ORDER BY r.id"
    ).fetchall()
    assert rows[0]["message_id"] == "<early@test>" and rows[0]["duplicate_of"] is None
    assert rows[1]["duplicate_of"] == rows[0]["id"]


def test_unknown_title_goes_to_pending(conn: sqlite3.Connection) -> None:
    html = SAMPLE_HTML.replace("『Java後端工程師』研發部｜台北", "『資料科學家』研發部｜台北")
    result = store.import_eml(conn, make_eml("<m3@test>", html=html))
    assert result.job_id is None  # 待指派，不刪不藏
    assert conn.execute("SELECT job_id FROM resumes WHERE id = ?", (result.resume_id,)).fetchone()[0] is None


def test_unsupported_format_is_left_for_later(conn: sqlite3.Connection) -> None:
    msg = EmailMessage()
    msg["From"] = "someone@example.com"
    msg["Subject"] = "隨便一封信"
    msg["Date"] = "Thu, 01 Oct 2026 09:30:00 +0800"
    msg["Message-ID"] = "<x@test>"
    msg.set_content("hello")
    assert store.import_eml(conn, msg.as_bytes()).outcome == "不支援的格式"
    assert conn.execute("SELECT COUNT(*) FROM processed_messages").fetchone()[0] == 0


def test_raw_fields_keep_everything_and_flag_sensitive(conn: sqlite3.Connection) -> None:
    sql = PROPOSED_RAW_TABLE.read_text(encoding="utf-8").split("```sql", 1)[1].split("```", 1)[0]
    conn.executescript(sql)  # 模擬欣芮套用提案的 migration
    store.import_eml(conn, make_eml("<m1@test>"))
    rows = {(r["section"], r["field"]): (r["value"], r["is_sensitive"]) for r in conn.execute("SELECT * FROM email_raw_fields")}
    assert rows[("求職者希望條件", "希望待遇")] == ("月薪 60,000 元", 0)
    assert rows[("工作經歷2", "工作性質")] == ("兼職", 0)
    # 敏感欄位原樣保存，但標記（依逐字稿：不評分、不給主管）
    assert rows[("表頭", "姓名列")] == ("29歲　男", 1)
    assert rows[("個人資料", "基本資料")] == ("86年次", 1)
    assert conn.execute("SELECT COUNT(*) FROM email_raw_fields WHERE is_sensitive = 1").fetchone()[0] == 2
