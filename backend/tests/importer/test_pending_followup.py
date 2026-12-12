# 追問先到、原應徵信後到：待處理的追問要自動掛上（不必重新匯入追問）
from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from email.message import EmailMessage
from pathlib import Path

import pytest

from backend import db
from backend.features.importer import store

from .test_store import make_eml


def reply(message_id: str, sender: str = "ming.wang@example.com") -> bytes:
    msg = EmailMessage()
    msg["From"] = f"王小明 <{sender}>"
    msg["To"] = "hr@company.example.com"
    msg["Subject"] = "Re: A人力銀行應徵履歷【『Java後端工程師』研發部｜台北】王小明(臺中市)"
    msg["Date"] = "Sat, 03 Oct 2026 10:00:00 +0800"
    msg["Message-ID"] = message_id
    msg.set_content("您好，想確認我的應徵信是否有收到，謝謝。")
    return msg.as_bytes()


@pytest.fixture
def conn(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[sqlite3.Connection]:
    monkeypatch.setattr(db, "ROOT", tmp_path)
    db.init_db(tmp_path / "t.db")
    with closing(db.get_conn(tmp_path / "t.db")) as c:
        yield c


def kinds(conn: sqlite3.Connection) -> list[str]:
    return [r["kind"] for r in conn.execute("SELECT kind FROM emails ORDER BY id")]


def test_followup_first_then_original_attaches_automatically(conn: sqlite3.Connection) -> None:
    assert store.import_eml(conn, reply("<re-1@test>"), client=None).outcome == "追問（找不到原應徵信）"
    conn.commit()
    assert conn.execute("SELECT COUNT(*) FROM pending_followups").fetchone()[0] == 1

    result = store.import_eml(conn, make_eml("<orig-1@test>"), client=None)
    conn.commit()
    assert result.outcome == "新增"
    assert kinds(conn) == ["應徵", "追問"]
    assert conn.execute("SELECT COUNT(*) FROM pending_followups").fetchone()[0] == 0
    row = conn.execute("SELECT kind, resume_id FROM processed_messages WHERE message_id = '<re-1@test>'").fetchone()
    assert (row["kind"], row["resume_id"]) == ("追問", result.resume_id)


def test_pending_followup_from_other_sender_stays_pending(conn: sqlite3.Connection) -> None:
    store.import_eml(conn, reply("<re-2@test>", sender="someone.else@example.com"), client=None)
    conn.commit()
    store.import_eml(conn, make_eml("<orig-2@test>"), client=None)
    conn.commit()
    assert kinds(conn) == ["應徵"]
    assert conn.execute("SELECT COUNT(*) FROM pending_followups").fetchone()[0] == 1


def test_pending_followup_is_kept_when_raw_file_is_missing(conn: sqlite3.Connection, tmp_path: Path) -> None:
    store.import_eml(conn, reply("<re-3@test>"), client=None)
    conn.commit()
    for path in (tmp_path / "data").rglob("*.eml"):  # 把所有原檔刪掉，模擬檔案遺失
        path.unlink()
    store.import_eml(conn, make_eml("<orig-3@test>"), client=None)
    conn.commit()
    assert kinds(conn) == ["應徵"]
    assert conn.execute("SELECT COUNT(*) FROM pending_followups").fetchone()[0] == 1
