# 開發用解析紀錄：開關、不存 Message-ID 原文、資料表移除後匯入照常運作
from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path

import pytest

from backend import db
from backend.features.importer import store

from .test_store import make_eml


@pytest.fixture
def conn(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[sqlite3.Connection]:
    monkeypatch.setattr(db, "ROOT", tmp_path)
    monkeypatch.delenv("TL_DEV_PARSE_LOG", raising=False)
    db.init_db(tmp_path / "t.db")
    with closing(db.get_conn(tmp_path / "t.db")) as c:
        yield c


def runs(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute("SELECT * FROM dev_parse_runs ORDER BY id").fetchall()


def test_off_by_default_writes_nothing(conn: sqlite3.Connection) -> None:
    store.import_eml(conn, make_eml("<p-1@test>"), client=None)
    conn.commit()
    assert runs(conn) == []


def test_on_records_parser_and_outcome_without_raw_message_id(
    conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TL_DEV_PARSE_LOG", "1")
    result = store.import_eml(conn, make_eml("<secret-id-123@test>"), client=None)
    conn.commit()
    (row,) = runs(conn)
    assert row["outcome"] == result.outcome == "新增"
    assert row["parser"] == "104"  # 寫入前統一為新的平台名稱（見 store.normalize_source）
    assert row["ai_provider"] is None  # 沒有 AI
    assert row["fields_filled"] and row["fields_filled"] > 0
    assert row["duration_ms"] >= 0
    assert "secret-id-123" not in row["message_key"]
    assert len(row["message_key"]) == 32


def test_unsupported_format_is_logged(conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch) -> None:
    from email.message import EmailMessage

    monkeypatch.setenv("TL_DEV_PARSE_LOG", "1")
    msg = EmailMessage()
    msg["From"] = "someone@example.com"
    msg["Subject"] = "隨便"
    msg["Date"] = "Thu, 01 Oct 2026 09:30:00 +0800"
    msg["Message-ID"] = "<u-1@test>"
    msg.set_content("hi")
    store.import_eml(conn, msg.as_bytes(), client=None)
    conn.commit()
    assert [r["outcome"] for r in runs(conn)] == ["不支援的格式"]


def test_import_still_works_after_table_is_removed(conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TL_DEV_PARSE_LOG", "1")
    conn.execute("DROP TABLE dev_parse_runs")  # 模擬上線前移除資料表
    conn.commit()
    result = store.import_eml(conn, make_eml("<p-2@test>"), client=None)
    conn.commit()
    assert result.outcome == "新增"
