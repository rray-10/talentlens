# 寫入失敗時：紀錄只存例外類別，不存例外文字；附件檢查在交易之外完成
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from backend.features.importer import store
from backend.features.importer.store import import_eml

from .test_store import conn, make_eml  # noqa: F401  (共用的資料庫夾具)


def test_db_error_is_recorded_by_class_name_only(conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch) -> None:
    secret = "INSERT INTO resumes 含有敏感內容 王小明 0912345678"

    def boom(*args: object, **kwargs: object) -> int:
        raise sqlite3.OperationalError(secret)

    monkeypatch.setattr(store, "_insert_resume", boom)
    result = import_eml(conn, make_eml("<err-1@example.com>"), client=None)

    assert result.outcome == "處理失敗"
    assert secret not in (result.error or "")
    assert "OperationalError" in (result.error or "")
    row = conn.execute("SELECT kind, last_error FROM processed_messages").fetchone()
    assert row["kind"] == "處理失敗"
    assert row["last_error"] == "OperationalError"
    assert "敏感" not in row["last_error"]


def test_attachments_are_prepared_before_the_transaction(
    conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    calls: list[str] = []
    real_prepare = store._prepare_attachments

    def tracking_prepare(mail):  # type: ignore[no-untyped-def]
        calls.append("prepare")
        assert not conn.in_transaction  # 掃描發生時尚未開始寫入交易
        return real_prepare(mail)

    monkeypatch.setattr(store, "_prepare_attachments", tracking_prepare)
    import_eml(conn, make_eml("<tx-1@example.com>"), client=None)
    assert calls == ["prepare"]
